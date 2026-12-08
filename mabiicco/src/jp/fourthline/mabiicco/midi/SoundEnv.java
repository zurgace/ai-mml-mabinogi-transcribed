/*
 * Copyright (C) 2022-2023 たんらる
 */

package jp.fourthline.mabiicco.midi;

import static jp.fourthline.mabiicco.AppResource.appText;

import jp.fourthline.mabiicco.ui.SettingButtonGroupItem;

public enum SoundEnv implements SettingButtonGroupItem {
	MABINOGI("mabinogi", true, "instrument", 0, true),
	ARCHEAGE("archeage", false, "aaInstrument", 1, true),
	OTHER("other", false, null, 1, false);

	private final String name;
	private final boolean useDLS;

	/** File name prefix for the instrument info */
	private final String instrumentName;

	/** Octave shift for the piano roll display */
	private final int octDelta;

	/** Whether to convert instrument names when loading the default sound bank */
	private final boolean nameConvertForDefaultSoundBank;

	SoundEnv(String name, boolean useDLS, String instrumentName, int octDelta, boolean nameConvertForDefaultSoundBank) {
		this.name = appText("menu.sound_env." + name);
		this.useDLS = useDLS;
		this.instrumentName = instrumentName;
		this.octDelta = octDelta;
		this.nameConvertForDefaultSoundBank = nameConvertForDefaultSoundBank;
	}

	@Override
	public String getButtonName() {
		return name;
	}

	public boolean useDLS() {
		return useDLS;
	}

	public String getInstrumentName() {
		return instrumentName;
	}

	public int pianoRollOctDelta() {
		return octDelta;
	}

	public boolean nameConvertForDefaultSoundBank() {
		return nameConvertForDefaultSoundBank;
	}
}
