/*
 * Copyright (C) 2021-2023 たんらる
 */

package jp.fourthline.mabiicco.ui.color;

import java.awt.Color;

import jp.fourthline.mabiicco.ui.SettingButtonGroupItem;

public enum ScaleColor implements SettingButtonGroupItem {
	C_MAJOR( "scale_color.c_major",  0), // C major, A minor
	G_MAJOR( "scale_color.g_major",  7), // G major, E minor
	D_MAJOR( "scale_color.d_major",  2), // D major, B minor
	A_MAJOR( "scale_color.a_major",  9), // A major, F# minor
	E_MAJOR( "scale_color.e_major",  4), // E major, C# minor
	B_MAJOR( "scale_color.b_major",  11), // B major, Cb major, G# minor, Ab minor
	Gb_MAJOR("scale_color.gb_major", 6), // F# major, Gb major, D# minor, Eb minor
	Db_MAJOR("scale_color.db_major", 1), // C# major, Db major, A# minor, Bb minor
	Ab_MAJOR("scale_color.ab_major", 8), // Ab major, F minor
	Eb_MAJOR("scale_color.eb_major", 3), // Eb major, C minor
	Bb_MAJOR("scale_color.bb_major", 10), // Bb major, G minor
	F_MAJOR( "scale_color.f_major",  5); // F major, D minor

	private final String name;
	private final int offset;
	ScaleColor(String name, int offset) {
		this.name = name;
		this.offset = offset;
	}

	@Override
	public String getButtonName() {
		return this.name;
	}

	public Color getColor(int index) {
		return ColorConstants.keyMajorColors[(index+offset)%12].get();
	}

	public static final Color BORDER_COLOR = new Color(0.6f, 0.6f, 0.6f); // for border lines

	private interface ColorConstants {
		ColorSet wKeyColor = ColorSet.create(new Color(0.9f, 0.9f, 0.9f), Color.decode("#AAAAAA")); // for white keys
		ColorSet bKeyColor = ColorSet.create(new Color(0.8f, 0.8f, 0.8f), Color.decode("#666666")); // for black keys
		ColorSet[] keyMajorColors = new ColorSet[] {
				wKeyColor, bKeyColor,   // B, B-
				wKeyColor, bKeyColor,   // A, A-
				wKeyColor, bKeyColor,   // G, G-
				wKeyColor,              // F
				wKeyColor, bKeyColor,   // E, E-
				wKeyColor, bKeyColor,   // D, E-
				wKeyColor				// C
		};
	}
}
