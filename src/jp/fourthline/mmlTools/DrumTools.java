/*
 * Copyright (C) 2013 たんらる
 */

package jp.fourthline.mmlTools;

import jp.fourthline.mmlTools.core.MMLTicks;
import jp.fourthline.mmlTools.core.MMLTokenizer;
import jp.fourthline.mmlTools.core.MMLTools;
import jp.fourthline.mmlTools.core.MelodyParser;
import jp.fourthline.mmlTools.core.MMLException;

/**
 * Splits drums into the harmony parts
 * Mabinogi's spec changed on 2011/12/15. (Harmony 1 and Harmony 2 can no longer be used)
 * @author たんらる
 */
public class DrumTools extends MMLTools {	

	private boolean makiOption = false;

	public DrumTools(String mml) {
		super(mml);
	}

	public double getOverSec() throws MMLException {
		return (getMabinogiTime() - getPlayTime());
	}

	public void setMakiOption(boolean value) {
		makiOption = value;
	}


	/**
	 * Cuts the melody part to the character count of the given rank (for percussion splitting)
	 * @param cutRank
	 */
	private void cutMMLDrum(ComposeRank cutRank) {
		MMLCutter cutter = new MMLCutter(mml_melody);
		mml_melody = cutter.cut(cutRank.getMelody(), makiOption);
		mml_chord1 = cutter.cut(cutRank.getChord1(), makiOption);	
		mml_chord2 = cutter.cut(cutRank.getChord2()+1000, false);
	}


	/**
	 * When splitting drums into harmonies, inserts rests so that Harmony 2 is at least as long as the song (for percussion splitting)
	 * Wanted results: the edited Chord2 and Oversec
	 * @throws MMLException
	 */
	private void drumChord2InsertPlaylength(boolean minText) throws MMLException {
		// total length - chord2 timing value
		double total_length = getPlayTime(); // compute the playing time before splitting
		double pre_chord2_length = chord2Parser.getPlayLengthByTempoList();
		double sub_length = total_length - pre_chord2_length;

		// add R to chord2
		double beats = (sub_length*96.0) / MMLTicks.getTick("1.");

		beats *= (32.0/60.0); // tempo / 60
		StringBuffer sb = new StringBuffer(mml_chord2);
		if (chord2Parser.getTempo() != 32) {
			sb.append("t32");
		}
		if (!chord2Parser.getMmlL().equals("1.")) {
			sb.append("l1.");
		}

		for (int i = 1; i < beats; i++) {
			sb.append('r');
		}

		if (!minText) { // end-adjustment mode
			sb.append(tailLength(beats));
		} else {    // minimum-character mode
			sb.append('r');
		}

		System.out.println("beats: "+beats);

		mml_chord2 = sb.toString();
		chord2Parser = new MelodyParser(mml_chord2, "4", chord1Parser.getTempo());

	}

	/**
	 * Code that reduces the OverTime amount
	 * @param time
	 * @return
	 */
	private String tailLength(double time) {
		String[] tickCandidate = {
				//				"1", "2", "3", "4", "5", "6", "7", "8", "12", "16", "32"
				"1", "2", "4", "8", "12", "16", "32"
		};
		double overTime = time - Math.floor(time);
		String result = "";

		try {
			for (int i = 0; i < tickCandidate.length; i++) {
				double overFollow = MMLTicks.getTick(tickCandidate[i])/51.20/11.25;
				if (overFollow < overTime) {
					overTime -= overFollow;
					result += "r" + tickCandidate[i];
				}
			} // for
		} catch (MMLException e) {
			return "<Internal_ERROR>";
		}

		return result;
	}


	public String makeForMabiMML(ComposeRank cutRank) throws MMLException {
		return makeForMabiMML(cutRank, true);
	}


	/**
	 * Splits the drum melody part into harmony parts at the given rank
	 * @param cutRank rank to split at
	 * @param minText end mode: false optimizes for time, true minimizes the character count.
	 * @return the MML after splitting
	 * @throws MMLException
	 */
	public String makeForMabiMML(ComposeRank cutRank, boolean minText) throws MMLException {
		cutMMLDrum(cutRank);

		parseMMLforMabinogi();
		parsePlayMode(true);

		if (mml_chord1 != "") {
			// Splitting edits the MML, so make sure it gets recalculated
			clearTimeCalc();
			drumChord2InsertPlaylength(minText);
		}

		return getMML();
	}

	/**
	 * Percussion volume adjustment table
	 * @param vol
	 * @return
	 */
	int convDrumVol(int vol) {
		int[] table = {
				0, 1, 1, 2, 3, 4, 4, 5, 6, 7, 7, 8, 9, 10, 10, 11 
		};

		if ( (vol < 0) || (vol >= table.length) ) {
			return 0;
		}

		return table[vol];
	}

	/**
	 * Scales the volume to 2/3.
	 * Custom implementation for speed.
	 * Must be run before splitting.
	 * @throws MMLException
	 */
	public String disDrumVolume() throws MMLException {
		MMLTokenizer mt = new MMLTokenizer(mml_melody);
		StringBuffer sb = new StringBuffer(mml_melody.length());

		while (mt.hasNext()) {
			String item = mt.next();
			if (item.startsWith("v") || item.startsWith("V")) {
				String vol = item.substring(1);
				int volInt = Integer.parseInt(vol);
				volInt = convDrumVol(volInt);

				sb.append(item.charAt(0));
				sb.append(volInt);
			} else {
				sb.append(item);
			}
		}

		String result = sb.toString();
		mml_melody = result;
		return result;
	}

}


/**
 * Splits the MML (for percussion splitting)
 *
 */
class MMLCutter {
	private String mml_src;

	public MMLCutter(String mml) {
		mml_src = mml;
	}

	private int alignMaki(int cut) {
		MMLTokenizer tokenizer = new MMLTokenizer(mml_src);

		while (cut >= 0) {
			int backIndex = tokenizer.backSearchToken(cut);
			if (backIndex < 0) {
				return -1;
			} else if ( MMLTokenizer.isNote( mml_src.charAt(backIndex)) ) {
				break;
			} else {
				cut = backIndex;
			}
		}

		return cut;
	}

	public String cut(int cut, boolean maki) {
		if (mml_src.length() <= cut) {
			String result = mml_src;
			mml_src = "";

			return result;
		}

		while (!MMLTokenizer.isToken(mml_src.charAt(cut))) {
			cut--;
		}

		if (maki) {
			cut = alignMaki(cut);
		}

		String result = mml_src.substring(0, cut);
		String strL = "";

		if (maki) {
			try {
				MelodyParser parser = new MelodyParser(result);
				String lastL = parser.getMmlL();
				if ( !lastL.equals("4") ) {  // not if 4 then, next part start L token
					strL = "l" + lastL;
				}
			} catch (MMLException e) {}
		}

		mml_src = mml_src.substring(cut);
		if ( (mml_src.charAt(0) != 'l') && (mml_src.charAt(0) != 'L') ) {
			mml_src = strL + mml_src;
		}

		return result;
	}
}
