/*
 * Copyright (C) 2014-2024 たんらる
 */

package jp.fourthline.mmlTools.core;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

import jp.fourthline.mmlTools.ComposeRank;


/**
 * Basic MML tool.
 * Handles the {@code MML@aaa,bbb,ccc;} format.
 */
public final class MMLText {
	private static final int DEFAULT_PART_NUM = 4;
	private final String[] text;

	/** Option that excludes the song part and increases the character count of the other parts (2021/11/18 MabiKR) */
	private boolean excludeSongPart = false;

	/** String inserted when the melody part is empty, so the composing skill doesn't reject it */
	private static String melody_empty_str = "";

	public static void setMelodyEmptyStr(String str) {
		MMLText.melody_empty_str = str;
	}

	public static String getMelodyEmptyStr() {
		return MMLText.melody_empty_str;
	}

	public MMLText() {
		text = new String[ DEFAULT_PART_NUM ];
		for (int i = 0; i < text.length; i++) {
			text[i] = "";
		}
	}

	public MMLText setMMLText(String mml) {
		if (!mml.startsWith("MML@")) {
			mml = "";
			return this;
		}

		int start = 4;
		int end = mml.indexOf(";");
		if (end <= 0)
			end = mml.length();

		mml = mml.substring(start, end);

		String[] parts = mml.split(",");
		setMMLText(parts);
		return this;
	}

	public MMLText setMMLText(String[] parts) {
		for (int i = 0; (i < parts.length) && (i < this.text.length); i++) {
			this.text[i] = parts[i];
		}
		return this;
	}

	public MMLText setMMLText(String text, int partIndex) {
		if (partIndex < this.text.length) {
			this.text[partIndex] = text;
		} else {
			throw new IndexOutOfBoundsException();
		}

		return this;
	}

	public MMLText setMMLText(String melody, String chord1, String chord2, String songEx) {
		if (melody == null) {
			melody = "";
		}
		if (chord1 == null) {
			chord1 = "";
		}
		if (chord2 == null) {
			chord2 = "";
		}
		if (songEx == null) {
			songEx = "";
		}

		String[] parts = { melody, chord1, chord2, songEx };
		setMMLText(parts);
		return this;
	}

	public boolean isEmpty() {
		for (String s : this.text) {
			if (s.length() > 0) {
				return false;
			}
		}
		return true;
	}

	public String getText(int index) {
		if (index < this.text.length) {
			return this.text[index];
		}
		return "";
	}

	/**
	 * Gets the melody part text.
	 * Don't reference text[0] directly anywhere else.
	 * @return
	 */
	private String melodyPart() {
		// If both the melody and song parts are empty but the score has text, put one character in the melody part.
		String melody_part = text[0];
		if (( melody_part.length() == 0) && ((this.text[1].length() != 0) || (this.text[2].length() != 0)) && !validSongPart() ) {
			melody_part = MMLText.melody_empty_str;
		}
		return melody_part;
	}

	/**
	 * Gets the MML in {@code MML@aaa,bbb,ccc,ddd;} format
	 *   ddd: not output if there is no song part.
	 * @return string in {@code MML@aaa,bbb,ccc,ddd;} format
	 */
	public String getMML() {;
	String mml = "MML@"
			+ melodyPart() + ","
			+ this.text[1]+ ","
			+ this.text[2];
	if (validSongPart()) {
		mml += "," + this.text[3];
	}

	mml += ";";
	return mml;
	}

	private boolean validSongPart() {
		return (!this.excludeSongPart) && (this.text[3].length() > 0);
	}

	public ComposeRank mmlRank() {
		if (!this.excludeSongPart) {
			return ComposeRank.mmlRank(melodyPart(), this.text[1], this.text[2], this.text[3]);
		} else {
			return ComposeRank.mmlExcludeSongRank(melodyPart(), this.text[1], this.text[2], "");
		}
	}

	/**
	 * Creates a formatted string showing the composing rank.
	 * If there is a song part, shows all four parts.
	 * @return the formatted string
	 */
	public String mmlRankFormat() {
		String str = "Rank "
				+ this.mmlRank().getRank() + " "
				+ "( " + melodyPart().length()
				+ ", " + this.text[1].length()
				+ ", " + this.text[2].length();
		if (validSongPart()) {
			str += ", " + this.text[3].length();
		}

		str += " )";
		return str;
	}

	/**
	 * Splits by rank (MML collection)
	 * @param rank
	 * @return
	 */
	public List<MMLText> splitMML(ComposeRank rank) {
		int[] cut = { rank.getMelody(), rank.getChord1(), rank.getChord2(), rank.getMelody() };
		StringBuffer[] sb = new StringBuffer[cut.length];
		for (int i = 0; i < sb.length; i++) {
			sb[i] = new StringBuffer(text[i]);
		}

		ArrayList<MMLText> mmlList = new ArrayList<>();
		while (Arrays.asList(sb).stream().anyMatch(s -> s.length() != 0)) {
			String[] parts = new String[sb.length];
			for (int i = 0; i < sb.length; i++) {
				int min = Math.min( sb[i].length(), cut[i] );
				parts[i] = sb[i].substring(0, min);
				sb[i].delete(0, min);
			}
			MMLText item = new MMLText().setMMLText(parts);
			item.setExcludeSongPart(this.isExcludeSongPart());
			mmlList.add( item );
		}
		return mmlList;
	}

	public boolean isExcludeSongPart() {
		return excludeSongPart;
	}

	public void setExcludeSongPart(boolean b) {
		this.excludeSongPart = b;
	}

	public MMLText join(MMLText t) {
		for (int i = 0; i < text.length; i++) {
			text[i] = text[i].concat(t.text[i]);
		}
		return this;
	}
}
