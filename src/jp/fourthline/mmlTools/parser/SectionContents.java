/*
 * Copyright (C) 2014 たんらる
 */

package jp.fourthline.mmlTools.parser;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.UnsupportedEncodingException;
import java.util.LinkedList;
import java.util.List;

/**
 * Handles text split into sections.
 * [section-name]
 * text...
 */
public final class SectionContents {
	private final String name;
	private final StringBuilder buffer = new StringBuilder();

	private SectionContents(String name) {
		this.name = name;
	}

	/**
	 * Gets the section name.
	 * @return
	 */
	public String getName() {
		return name;
	}

	/**
	 * Gets the section contents (the text... part).
	 * @return
	 */
	public String getContents() {
		return buffer.toString();
	}

	/**
	 * Creates a list of sections from an InputStream.
	 * @param istream
	 * @return
	 */
	public static List<SectionContents> makeSectionContentsByInputStream(InputStream istream) {
		return makeSectionContentsByInputStream(istream, "UTF-8");
	}

	/**
	 * Creates a list of sections from an InputStream.
	 * @param istream
	 * @param charsetName
	 * @return
	 */
	public static List<SectionContents> makeSectionContentsByInputStream(InputStream istream, String charsetName) {
		LinkedList<SectionContents> contentsList = new LinkedList<>();
		try {
			InputStreamReader reader = new InputStreamReader(istream, charsetName);
			new BufferedReader(reader).lines().forEach(s -> {
				if (s.startsWith("[")) {
					contentsList.add( new SectionContents(s) );
				} else if (contentsList.size() > 0) {
					SectionContents section = contentsList.getLast();
					section.buffer.append(s).append('\n');
				}
			});
		} catch (UnsupportedEncodingException e) {}

		return contentsList;
	}
}
