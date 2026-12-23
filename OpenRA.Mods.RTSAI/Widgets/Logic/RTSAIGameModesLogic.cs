using System;
using OpenRA.Widgets;
using OpenRA.Mods.RTSAI.Traits;
using OpenRA.Mods.Common.Widgets;

namespace OpenRA.Mods.RTSAI.Widgets.Logic
{
	// Runs only under the explicit local acceptance harness. Use the real notice handler.
	public sealed class RTSAIPreviewAcceptanceLogic : ChromeLogic
	{
		[ObjectCreator.UseCtor]
		public RTSAIPreviewAcceptanceLogic(Widget widget)
		{
			var target = Environment.GetEnvironmentVariable("RTSAI_VERIFY_MODE_SWITCH");
			if (target == "rtsai" || target == "rtsai-topdown" || Environment.GetEnvironmentVariable("RTSAI_VERIFY_LIBRARY_HANDOFF") == "1")
				Game.RunAfterTick(() => widget.Get<ButtonWidget>("CONTINUE_BUTTON").OnClick());
		}
	}

	public sealed class RTSAIGameModesLogic : ChromeLogic
	{
		[ObjectCreator.UseCtor]
		public RTSAIGameModesLogic(Widget widget, World world)
		{
			var button = widget.Get<ButtonWidget>("GAME_MODES_BUTTON");
			button.GetText = () => Game.ModData.Manifest.Id == "rtsai-classic-core" ? "Game mode: Classic" : "Game mode: RA2";
			button.OnClick = () => Ui.OpenWindow("RTSAI_GAME_MODES", new WidgetArgs { { "world", world } });
			button.IsVisible = () => Library.NativeGameLibrary.HubInstalled;
			// Local acceptance harness: exercise the real dialog and reload, once per process.
			var target = Environment.GetEnvironmentVariable("RTSAI_VERIFY_MODE_SWITCH");
			if (target == "rtsai" || target == "rtsai-topdown")
			{
				Environment.SetEnvironmentVariable("RTSAI_VERIFY_MODE_SWITCH", null);
				Game.RunAfterTick(() =>
				{
					button.OnClick();
					Ui.CurrentWindow().Get<ButtonWidget>(target == "rtsai" ? "ISOMETRIC_MODE" : "CLASSIC_MODE").OnClick();
				});
			}
		}
	}

	public sealed class RTSAIGameModeDialogLogic : ChromeLogic
	{
		[ObjectCreator.UseCtor]
		public RTSAIGameModeDialogLogic(Widget widget)
		{
			widget.Get<ButtonWidget>("CLASSIC_MODE").OnClick = () => Switch("rtsai-classic-core");
			widget.Get<ButtonWidget>("ISOMETRIC_MODE").OnClick = () => Switch("rtsai");
			var settings = Game.ModData.GetSettings<RTSAIModeSettings>();
			var language = widget.Get<ButtonWidget>("VOICE_LANGUAGE");
			language.GetText = () => RTSAISettings.Normalize(RTSAIModePreferences.CurrentVoiceLanguage()) == "en"
				? "Unit voices: English" : "Unit voices: Faction language";
			language.OnClick = () =>
			{
				settings.VoiceLanguage = RTSAISettings.Normalize(RTSAIModePreferences.CurrentVoiceLanguage()) == "en" ? "faction" : "en";
				Game.Settings.Save();
			};
			widget.Get<ButtonWidget>("CANCEL").OnClick = Ui.CloseWindow;
		}

		static void Switch(string mode)
		{
			Ui.CloseWindow();
			if (mode == Game.ModData.Manifest.Id)
				return;
			Game.RunAfterTick(() => Game.InitializeMod(Game.Mods[mode], new Arguments()));
		}
	}
}
