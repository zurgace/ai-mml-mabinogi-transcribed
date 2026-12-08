/*
 * Copyright (C) 2013 たんらる
 */

package jp.fourthline.mmlTools;

import jp.fourthline.mmlTools.core.MMLTokenizer;
import jp.fourthline.mmlTools.core.MMLException;


/**
 * Converts normal MML to MML for the xylophone
 * @author たんらる
 *
 */
public class XylophoneMML {
	/**
	 * false: convert normal -> xylophone
	 * true: convert xylophone -> normal
	 */
	private boolean backMode = false;


	/**
	 * @return the converted MML
	 */
	public String conv(String mml) throws MMLException {
		return this.conv(mml, false);
	}

	/**
	 * @return the converted MML
	 */
	public String conv(String mml, boolean backMode) throws MMLException {
		MMLTokenizer mt = new MMLTokenizer(mml);
		this.backMode = backMode;

		StringBuilder sb = new StringBuilder();

		boolean toHighOct = false; // true while in the a, a+, b-, b, c- range

		while (mt.hasNext()) {
			String token = mt.next();

			System.out.print(" ["+token+"] ");

			boolean nextTo = false;
			if ( MMLTokenizer.isNote(token.charAt(0)) ) {
				System.out.print("*");
				if (token.charAt(0) == 'n' || token.charAt(0) == 'N') {
					token = absConv(token);
				} else {
					nextTo = isHighPos(token);

					if (!backMode) {
						if ( (toHighOct) && (!nextTo) ) {
							sb.append("<");
						}
						if ( (!toHighOct) && (nextTo) ) {
							sb.append(">");
						}
					} else {
						if ( (toHighOct) && (!nextTo) ) {
							sb.append(">");
						}
						if ( (!toHighOct) && (nextTo) ) {
							sb.append("<");
						}
					}

					toHighOct = nextTo;
				}
			}

			sb.append(token);
		}

		String result = sb.toString();
		result = result.replaceAll("><", "");
		result = result.replaceAll("<>", "");

		return result;
	}



	/**
	 * Converts n, N absolute values
	 * @param token
	 * @return
	 */
	private String absConv(String token) {
		int note = Integer.parseInt( token.substring(1) );
		int tNote = note%12;

		switch (tNote) {
		case 9: // A
		case 10: // A#
		case 11: // B
			if (!backMode) {
				note += 12;
			} else {
				note -= 12;
			}
		}

		return ""+token.charAt(0)+note;
	}

	private boolean isHighPos(String token) {
		boolean result = false;
		token = MMLTokenizer.noteName(token);
		token = token.toLowerCase();

		if ( (token.equals("a") ) ||
				(token.equals("a+") ) ||
				(token.equals("a#") ) ||
				(token.equals("b-") ) ||
				(token.equals("b") ) ||
				(token.equals("c-") ) ) {
			System.out.print("!");
			result = true;
		}

		return result;
	}
}
