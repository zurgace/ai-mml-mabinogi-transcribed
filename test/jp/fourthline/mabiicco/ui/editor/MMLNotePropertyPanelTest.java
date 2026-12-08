/*
 * Copyright (C) 2015 たんらる
 */

package jp.fourthline.mabiicco.ui.editor;

import static org.junit.Assert.*;

import java.lang.reflect.Field;
import java.util.List;

import javax.swing.AbstractButton;
import javax.swing.JComponent;

import org.junit.Test;

import jp.fourthline.mmlTools.MMLEventList;
import jp.fourthline.mmlTools.MMLNoteEvent;

public final class MMLNotePropertyPanelTest {

	private void assertNotePropertyEnabled(MMLNotePropertyPanel panel, String name, boolean b) {
		try {
			Field field = panel.getClass().getDeclaredField(name);
			field.setAccessible(true);
			boolean actual = ((JComponent)field.get(panel)).isEnabled();
			assertEquals(b, actual);
		} catch (NoSuchFieldException | SecurityException | IllegalArgumentException | IllegalAccessException e) {
			fail(e.getMessage());
		}
	}

	private void setNotePropertySelected(MMLNotePropertyPanel panel, String name, boolean b) {
		try {
			Field field = panel.getClass().getDeclaredField(name);
			field.setAccessible(true);
			((AbstractButton)field.get(panel)).setSelected(b);
		} catch (NoSuchFieldException | IllegalArgumentException | IllegalAccessException  e) {
			fail(e.getMessage());
		}
	}

	private void assertCheckBoxStatus(String mml,
			boolean velocityCheckBox,            // velocity command checkbox
			boolean velocityValueField,          // velocity input field
			boolean incDecrVelocityEditOption,   // increment/decrement checkbox
			boolean tuningNoteCheckBox,          // tuning checkbox
			boolean tuningBaseList               // tuning setting
			) {
		MMLEventList eventList = new MMLEventList(mml);
		List<MMLNoteEvent> noteList = eventList.getMMLNoteEventList();
		MMLNoteEvent[] noteEvent = new MMLNoteEvent[] { noteList.get(1), noteList.get(2) };
		MMLNotePropertyPanel panel = new MMLNotePropertyPanel(noteEvent, eventList);

		assertNotePropertyEnabled(panel, "velocityCheckBox", velocityCheckBox);
		assertNotePropertyEnabled(panel, "velocityValueField", velocityValueField);
		assertNotePropertyEnabled(panel, "incDecrVelocityEditOption", incDecrVelocityEditOption);
		assertNotePropertyEnabled(panel, "tuningNoteCheckBox", tuningNoteCheckBox);
		assertNotePropertyEnabled(panel, "tuningBaseList", tuningBaseList);
	}

	@Test
	public void test() {
		assertCheckBoxStatus(
				"abc",
				true,    // velocity command checkbox
				false,   // velocity input field
				false,   // increment/decrement checkbox
				true,    // tuning checkbox
				false);  // tuning setting
		assertCheckBoxStatus(
				"av5bc",
				true,    // velocity command checkbox
				true,    // velocity input field
				false,   // increment/decrement checkbox
				true,    // tuning checkbox
				false);  // tuning setting
		assertCheckBoxStatus(
				"al64b&b&b&b&b&b&b&bc",
				true,    // velocity command checkbox
				false,   // velocity input field
				false,   // increment/decrement checkbox
				false,   // tuning checkbox
				false);  // tuning setting
		assertCheckBoxStatus(
				"al64b&b&b&b&b&b&b&bc&c&c&c&c&c&c&c",
				true,    // velocity command checkbox
				false,   // velocity input field
				false,   // increment/decrement checkbox
				true,    // tuning checkbox
				true);   // tuning setting
		assertCheckBoxStatus(
				"al64b&b&b&b&b&b&b&bl32c&c&c&c&c&c&c&c",
				true,    // velocity command checkbox
				false,   // velocity input field
				false,   // increment/decrement checkbox
				false,   // tuning checkbox
				false);  // tuning setting
	}

	@Test
	public void test_editVelocityOptionView() {
		MMLEventList eventList = new MMLEventList("abc");
		List<MMLNoteEvent> noteList = eventList.getMMLNoteEventList();
		MMLNoteEvent[] noteEvent = new MMLNoteEvent[] { noteList.get(1), noteList.get(2) };
		MMLNotePropertyPanel panel = new MMLNotePropertyPanel(noteEvent, eventList);

		// Velocity command not selected.
		assertNotePropertyEnabled(panel, "velocityCheckBox", true);
		assertNotePropertyEnabled(panel, "velocityValueField", false);
		assertNotePropertyEnabled(panel, "onlySelectedNoteOption", true);
		assertNotePropertyEnabled(panel, "incDecrVelocityEditOption", false);
		assertNotePropertyEnabled(panel, "velocityValueField2", false);

		// Select the velocity command.
		setNotePropertySelected(panel, "velocityCheckBox", true);
		panel.actionPerformed(null);
		assertNotePropertyEnabled(panel, "velocityCheckBox", true);
		assertNotePropertyEnabled(panel, "velocityValueField", true);
		assertNotePropertyEnabled(panel, "onlySelectedNoteOption", true);
		assertNotePropertyEnabled(panel, "incDecrVelocityEditOption", false);
		assertNotePropertyEnabled(panel, "velocityValueField2", false);

		// Change only the selected notes.
		setNotePropertySelected(panel, "onlySelectedNoteOption", true);
		panel.actionPerformed(null);
		assertNotePropertyEnabled(panel, "velocityCheckBox", false);
		assertNotePropertyEnabled(panel, "velocityValueField", true);
		assertNotePropertyEnabled(panel, "onlySelectedNoteOption", true);
		assertNotePropertyEnabled(panel, "incDecrVelocityEditOption", true);
		assertNotePropertyEnabled(panel, "velocityValueField2", false);

		// Specify the increment/decrement amount.
		setNotePropertySelected(panel, "incDecrVelocityEditOption", true);
		panel.actionPerformed(null);
		assertNotePropertyEnabled(panel, "velocityCheckBox", false);
		assertNotePropertyEnabled(panel, "velocityValueField", false);
		assertNotePropertyEnabled(panel, "onlySelectedNoteOption", true);
		assertNotePropertyEnabled(panel, "incDecrVelocityEditOption", true);
		assertNotePropertyEnabled(panel, "velocityValueField2", true);
	}
}
