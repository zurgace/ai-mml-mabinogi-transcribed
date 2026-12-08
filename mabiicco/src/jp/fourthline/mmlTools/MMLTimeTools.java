/*
 * Copyright (C) 2013 たんらる
 */

package jp.fourthline.mmlTools;


import java.util.Map;

import jp.fourthline.mmlTools.core.MMLTools;
import jp.fourthline.mmlTools.core.MMLException;


/**
 * Playing time in Mabinogi
 * @author たんらる
 *
 */
public class MMLTimeTools extends MMLTools {
	public final static int CHECK_RANGE_N = 5;

	/**
	 * Pitch range check table
	 * Lute
	 * O1e-O7e    (16 @ 88)
	 * Flute
	 * O4c-O6b  (48 @ 83)
	 * Whistle
	 * O5c-O7e  (60 @ 88)
	 * Chalumeau
	 * O2c-O4b  (24 @ 59)
	 * Tuba
	 * O1c-O4b  (12 @ 59)
	 */
	final private int[] minTable = {
			16, 48, 60, 24, 12
	};
	final private int[] maxTable = {
			88, 83, 88, 59, 59
	};

	public MMLTimeTools(String mml, boolean drumMode) throws MMLException {
		super(mml);

		parseMMLforMabinogi();
		parsePlayMode(drumMode);
	}


	public boolean[] checkRange() {
		jp.fourthline.mmlTools.core.MelodyParser[] parser = {
				melodyParser, chord1Parser, chord2Parser
		};

		boolean[] result = new boolean[minTable.length];
		for (int i = 0; i < result.length; i++) {
			result[i] = true;
		}

		// Pitch range check for each instrument
		for (int tableIndex = 0; tableIndex < minTable.length; tableIndex++) {
			// Pitch range check for each part
			for (int i = 0; i < parser.length; i++) {
				int min = parser[i].getMinNote();
				int max = parser[i].getMaxNote();
				if ( (min < 0) || (max < 0) ) {
					continue;
				}

				if ( (minTable[tableIndex] > min) ||
						(maxTable[tableIndex] < max) ) {
					result[tableIndex] = false;
					break;
				}
			}
		}

		return result;
	}


	public Map<Integer, Integer> getPlayList() throws MMLException {
		return playParser.getTempoList();
	}

	public Map<Integer, Integer> getMelodyList() throws MMLException {
		return melodyParser.getTempoList();
	}

	public Map<Integer, Integer> getChord1List() throws MMLException {
		return chord1Parser.getTempoList();
	}

	public Map<Integer, Integer> getChord2List() throws MMLException {
		return chord2Parser.getTempoList();
	}
}
