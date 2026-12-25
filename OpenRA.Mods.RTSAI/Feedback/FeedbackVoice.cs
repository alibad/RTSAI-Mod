#region Copyright & License Information
/*
 * Copyright (c) The OpenRA Developers and Contributors
 * This file is part of OpenRA, which is free software. It is made
 * available to you under the terms of the GNU General Public License
 * as published by the Free Software Foundation, either version 3 of
 * the License, or (at your option) any later version. For more
 * information, see COPYING.
 */
#endregion

using System;
using System.Buffers.Binary;
using System.IO;
using System.Runtime.InteropServices;

namespace OpenRA.Mods.RTSAI.Feedback
{
	/// <summary>A spoken note: a mono 16-bit WAV, small enough for the inbox's 10 MB at its full length.</summary>
	public sealed record FeedbackVoice(byte[] Wav, int Seconds)
	{
		public const int SampleRate = 16000, MaxSeconds = 300, HeaderBytes = 44;

		public static FeedbackVoice FromSamples(byte[] pcm)
		{
			var wav = new byte[HeaderBytes + pcm.Length];
			var head = wav.AsSpan();
			"RIFF"u8.CopyTo(head);
			BinaryPrimitives.WriteInt32LittleEndian(head[4..], wav.Length - 8);
			"WAVEfmt "u8.CopyTo(head[8..]);
			BinaryPrimitives.WriteInt32LittleEndian(head[16..], 16);
			BinaryPrimitives.WriteInt16LittleEndian(head[20..], 1);
			BinaryPrimitives.WriteInt16LittleEndian(head[22..], 1);
			BinaryPrimitives.WriteInt32LittleEndian(head[24..], SampleRate);
			BinaryPrimitives.WriteInt32LittleEndian(head[28..], SampleRate * 2);
			BinaryPrimitives.WriteInt16LittleEndian(head[32..], 2);
			BinaryPrimitives.WriteInt16LittleEndian(head[34..], 16);
			"data"u8.CopyTo(head[36..]);
			BinaryPrimitives.WriteInt32LittleEndian(head[40..], pcm.Length);
			pcm.CopyTo(wav, HeaderBytes);
			return new FeedbackVoice(wav, (int)Math.Ceiling(pcm.Length / (SampleRate * 2.0)));
		}
	}

	/// <summary>The sound library the game plays through. The bundled SDL is built without audio.</summary>
	static class OpenAl
	{
		public const int Mono16 = 0x1101;

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern IntPtr alcCaptureOpenDevice([MarshalAs(UnmanagedType.LPUTF8Str)] string name, uint frequency, int format, int samples);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern byte alcCaptureCloseDevice(IntPtr device);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alcCaptureStart(IntPtr device);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alcCaptureSamples(IntPtr device, byte[] buffer, int samples);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alcGetIntegerv(IntPtr device, int name, int size, out int value);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern IntPtr alcOpenDevice(IntPtr name);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern byte alcCloseDevice(IntPtr device);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern IntPtr alcCreateContext(IntPtr device, IntPtr attributes);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alcDestroyContext(IntPtr context);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern byte alcSetThreadContext(IntPtr context);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alGenBuffers(int count, out uint buffer);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alDeleteBuffers(int count, ref uint buffer);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alBufferData(uint buffer, int format, byte[] data, int size, int frequency);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alGenSources(int count, out uint source);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alDeleteSources(int count, ref uint source);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alSourcei(uint source, int name, int value);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alGetSourcei(uint source, int name, out int value);

		[DllImport("soft_oal", CallingConvention = CallingConvention.Cdecl)]
		public static extern void alSourcePlay(uint source);
	}

	/// <summary>Records from the default microphone until Stop or the longest note. Game thread only.</summary>
	public sealed class VoiceRecorder : IDisposable
	{
		const int MaxBytes = FeedbackVoice.MaxSeconds * FeedbackVoice.SampleRate * 2;
		const int SamplesWaiting = 0x312;

		readonly MemoryStream samples = new();
		readonly byte[] buffer = new byte[8192];
		IntPtr microphone;
		int loudest;

		public VoiceRecorder()
		{
			// A test names a virtual device here, so that it never listens to the room: a wrong name opens nothing.
			var name = Environment.GetEnvironmentVariable("RTSAI_TEST_MICROPHONE");

			// The library holds up to two seconds between polls.
			microphone = OpenAl.alcCaptureOpenDevice(string.IsNullOrEmpty(name) ? null : name, FeedbackVoice.SampleRate, OpenAl.Mono16, 2 * FeedbackVoice.SampleRate);
			if (microphone == IntPtr.Zero)
				throw new InvalidOperationException("No microphone.");

			OpenAl.alcCaptureStart(microphone);
		}

		/// <summary>How loud the last moment was, 0 to 1.</summary>
		public float Level { get; private set; }
		public int SecondsLeft => (int)((MaxBytes - samples.Length) / (FeedbackVoice.SampleRate * 2));
		public bool Full => samples.Length >= MaxBytes;

		/// <summary>Nothing but zeroes: the system gave no sound, usually because the microphone is not allowed.</summary>
		public bool Silent => loudest == 0;

		public void Poll()
		{
			var peak = 0;
			while (!Full)
			{
				OpenAl.alcGetIntegerv(microphone, SamplesWaiting, 1, out var waiting);
				var read = 2 * Math.Min(Math.Min(waiting, buffer.Length / 2), (MaxBytes - (int)samples.Length) / 2);
				if (read <= 0)
					break;

				OpenAl.alcCaptureSamples(microphone, buffer, read / 2);
				samples.Write(buffer, 0, read);
				for (var i = 0; i < read; i += 2)
					peak = Math.Max(peak, Math.Abs((int)BinaryPrimitives.ReadInt16LittleEndian(buffer.AsSpan(i))));
			}

			loudest = Math.Max(loudest, peak);
			Level = Math.Max(peak / 32768f, Level * 0.85f);
		}

		/// <summary>The note, or null when nothing was recorded.</summary>
		public FeedbackVoice Stop()
		{
			Poll();
			Dispose();
			return samples.Length == 0 ? null : FeedbackVoice.FromSamples(samples.ToArray());
		}

		public void Dispose()
		{
			if (microphone != IntPtr.Zero)
				OpenAl.alcCaptureCloseDevice(microphone);

			microphone = IntPtr.Zero;
		}
	}

	/// <summary>
	/// Plays a recorded note back, on a device of its own: the game's sound may be muted, and its other threads keep
	/// using the game's own one meanwhile. Game thread only.
	/// </summary>
	public sealed class VoicePlayback : IDisposable
	{
		const int Buffer = 0x1009, SourceState = 0x1010, Playing = 0x1012, SampleOffset = 0x1025;

		readonly int length;
		IntPtr device, context;
		uint buffer, source;

		public VoicePlayback(FeedbackVoice voice)
		{
			device = OpenAl.alcOpenDevice(IntPtr.Zero);
			context = device == IntPtr.Zero ? IntPtr.Zero : OpenAl.alcCreateContext(device, IntPtr.Zero);
			if (context == IntPtr.Zero)
			{
				Dispose();
				throw new InvalidOperationException("No speaker.");
			}

			var samples = voice.Wav[FeedbackVoice.HeaderBytes..];
			length = samples.Length / 2;
			Use(() =>
			{
				OpenAl.alGenBuffers(1, out buffer);
				OpenAl.alBufferData(buffer, OpenAl.Mono16, samples, samples.Length, FeedbackVoice.SampleRate);
				OpenAl.alGenSources(1, out source);
				OpenAl.alSourcei(source, Buffer, (int)buffer);
				OpenAl.alSourcePlay(source);
			});
		}

		void Use(Action action)
		{
			OpenAl.alcSetThreadContext(context);
			try
			{
				action();
			}
			finally
			{
				// Back to the context the whole game shares.
				OpenAl.alcSetThreadContext(IntPtr.Zero);
			}
		}

		int Get(int name)
		{
			var value = 0;
			Use(() => OpenAl.alGetSourcei(source, name, out value));
			return value;
		}

		public float Position => (float)Get(SampleOffset) / Math.Max(1, length);
		public bool Finished => Get(SourceState) != Playing;

		public void Dispose()
		{
			if (source != 0)
				Use(() =>
				{
					OpenAl.alDeleteSources(1, ref source);
					OpenAl.alDeleteBuffers(1, ref buffer);
				});

			if (context != IntPtr.Zero)
				OpenAl.alcDestroyContext(context);

			if (device != IntPtr.Zero)
				OpenAl.alcCloseDevice(device);

			source = buffer = 0;
			context = device = IntPtr.Zero;
		}
	}
}
