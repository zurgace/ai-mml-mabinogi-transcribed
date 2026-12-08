/*
 * Copyright (C) 2014-2025 たんらる
 */

package jp.fourthline.mabiicco.midi;

import java.util.List;

import jp.fourthline.mabiicco.midi.InstClass.Options;

/**
 * Instrument type
 */
public interface InstType {
	/**
	 * Gets the valid parts.
	 * @return an array of size 4.
	 */
	boolean[] getEnablePart();

	/**
	 * @return true if it can be transposed, false if not.
	 */
	boolean allowTranspose();

	/**
	 * @return whether tempo output is allowed in the harmony parts.
	 */
	boolean allowTempoChordPart();

	/**
	 * Converts an MML V value to a MIDI velocity.
	 * @param mml_velocity
	 * @return the MIDI velocity.
	 */
	int convertVelocityMML2Midi(int mml_velocity);

	int convertNote2ValidIndex(int mml_note);

	/**
	 * Converts an MML note to a MIDI note.
	 * @param mml_note
	 * @param option
	 * @return
	 */
	int convertNoteMML2Midi(int mml_note, InstClass.Options option);

	/**
	 * Note check for display
	 * @param mml_note
	 * @param option
	 * @return
	 */
	boolean isValidNote(int mml_note, InstClass.Options option);

	/**
	 * Whether the option to exclude the song part is allowed.
	 * @return
	 */
	boolean allowExcludeSongPart();

	List<String> getFeature();

	/** Unusable instrument */
	InstType NONE = new NoneType();

	/** Normal instrument [ melody, chord1, chord2 ]. */
	InstType NORMAL = new NormalType();

	/** Percussion instrument [ melody ], cannot be transposed. */
	InstType PERCUSSION = new PercussionType(false);

	/** Percussion instrument [ melody ], can be transposed. (xylophone) */
	InstType KPUR = new PercussionType(true);

	/** Percussion instrument [ melody ], cannot be transposed, MML->MIDI conversion is random. */
	InstType PERCUSSION_MOBILE = new PercussionMobileType();

	/** Voice [ song ]. */
	InstType VOICE = new SongType();

	/** Chorus [ song ]. */
	InstType CHORUS = new SongType();

	/** Drums [ melody, chord1, chord2 ], cannot be transposed. */
	InstType DRUMS = new DrumsType();

	/**
	 * List of main instruments that can be used on their own.
	 */
	List<InstType> MAIN_INST_LIST = List.of(NORMAL, PERCUSSION, KPUR, VOICE, DRUMS, PERCUSSION_MOBILE);

	/**
	 * List of sub instruments that cannot be used on their own.
	 */
	List<InstType> SUB_INST_LIST = List.of(CHORUS);

	static InstType getInstType(String s) {
		switch (s) {
		case "0": return NONE;
		case "N": return NORMAL;
		case "P": return PERCUSSION;
		case "V": return VOICE;
		case "C": return CHORUS;
		case "K": return KPUR;
		case "D": return DRUMS;
		case "M": return PERCUSSION_MOBILE;
		default : throw new AssertionError();
		}
	}

	int VOICE_PLAYBACK_CHANNEL = 10;

	public static class NoneType extends NormalType {
		private NoneType() {
			super(NormalType.NONE_PART, false, false, false);
		}

		@Override
		public int convertVelocityMML2Midi(int mml_velocity) {
			return 0;
		}
	}

	/**
	 * Instrument with normal velocity that can be transposed. [ melody, chord1, chord2 ], transposable.
	 */
	public static class NormalType implements InstType {
		private static final boolean[] NONE_PART = new boolean[] { false, false, false, false };
		private static final boolean[] ONE_PART = new boolean[] { true, false, false, false };
		private static final boolean[] THREE_PART = new boolean[] { true, true, true, false };
		private static final boolean[] SONG_PART = new boolean[] { false, false, false, true };

		private final boolean[] enablePart;
		private final boolean allowTranspose;
		private final boolean allowTempoChordPart;
		private final boolean allowExcludeSongPart;

		private NormalType() {
			this(NormalType.THREE_PART, true, true, true);
		}

		private NormalType(boolean[] enablePart, boolean allowTranspose, boolean allowTempoChordPart, boolean allowExcludeSongPart) {
			this.enablePart = enablePart;
			this.allowTranspose = allowTranspose;
			this.allowTempoChordPart = allowTempoChordPart;
			this.allowExcludeSongPart = allowExcludeSongPart;
		}

		@Override
		public final boolean[] getEnablePart() {
			return this.enablePart;
		}

		@Override
		public final boolean allowTranspose() {
			return this.allowTranspose;
		}

		@Override
		public final boolean allowTempoChordPart() {
			return allowTempoChordPart;
		}

		@Override
		public int convertVelocityMML2Midi(int mml_velocity) {
			// Normal instrument.
			if (mml_velocity > 15) {
				mml_velocity = 15;
			} else if (mml_velocity < 0) {
				mml_velocity = 0;
			}
			return (mml_velocity * 8);
		}

		@Override
		public boolean allowExcludeSongPart() {
			return allowExcludeSongPart;
		}

		@Override
		public int convertNoteMML2Midi(int mml_note, InstClass.Options option) {
			return (mml_note + 12);
		}

		@Override
		public List<String> getFeature() {
			return List.of("NORMAL");
		}

		@Override
		public int convertNote2ValidIndex(int mml_note) {
			return (mml_note + 12);
		}

		@Override
		public boolean isValidNote(int mml_note, Options option) {
			var note = convertNoteMML2Midi(mml_note, option);
			if ((note >= 0) && (note < option.validList.length)) {
				return option.validList[note];
			}
			return false;
		}
	}

	/**
	 * Song. [ song ], transposable.
	 */
	public static class SongType extends NormalType {
		private SongType() {
			super(NormalType.SONG_PART, true, false, false);
		}

		@Override
		public List<String> getFeature() {
			return List.of("SONG PART");
		}
	}

	/**
	 * Drums. [ melody, chord1, chord2 ], not transposable.
	 */
	public static class DrumsType extends NormalType {
		private DrumsType() {
			super(NormalType.THREE_PART, false, true, true);
		}

		@Override
		public List<String> getFeature() {
			return List.of("DRUMS");
		}
	}

	/**
	 * Percussion instrument [ melody ], whether it can be transposed is specified.
	 */
	public static class PercussionType extends NormalType {
		private PercussionType(boolean allowTranspose) {
			super(NormalType.ONE_PART, allowTranspose, false, true);
		}

		@Override
		public List<String> getFeature() {
			return List.of("SINGLE PART", "VELOCITY CONVERT");
		}

		@Override
		public int convertVelocityMML2Midi(int mml_velocity) {
			// For percussion instruments, v11 is the max.
			if (mml_velocity > 11) {
				mml_velocity = 11;
			} else if (mml_velocity < 0) {
				mml_velocity = 0;
			}
			return (mml_velocity * 11);
		}
	}

	/**
	 * Mobile percussion instrument [ melody ], cannot be transposed, MML->MIDI conversion is random.
	 */
	public static class PercussionMobileType extends NormalType {
		private PercussionMobileType() {
			super(NormalType.ONE_PART, false, false, true);
		}

		@Override
		public List<String> getFeature() {
			return List.of("SINGLE PART", "RANDOM");
		}

		@Override
		public int convertNoteMML2Midi(int mml_note, InstClass.Options option) {
			if (mml_note < 0) {
				return mml_note;
			}
			if (option.validNoteList.length > 0) {
				int r = (int)(Math.random() * option.validNoteList.length);
				return option.validNoteList[r];
			}
			return super.convertNoteMML2Midi(mml_note, option);
		}

		@Override
		public boolean isValidNote(int mml_note, Options option) {
			return mml_note >= 0;
		}
	}
}
