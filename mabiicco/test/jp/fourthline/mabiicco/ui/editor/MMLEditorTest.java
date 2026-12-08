/*
 * Copyright (C) 2015-2025 たんらる
 */

package jp.fourthline.mabiicco.ui.editor;

import static org.junit.Assert.*;

import java.awt.Point;
import java.awt.event.InputEvent;
import java.awt.event.MouseEvent;
import java.lang.reflect.Field;
import java.util.List;

import javax.swing.JViewport;

import org.junit.AfterClass;
import org.junit.Before;
import org.junit.BeforeClass;
import org.junit.Test;

import jp.fourthline.UseLoadingDLS;
import jp.fourthline.mabiicco.IEditStateObserver;
import jp.fourthline.mabiicco.MabiIccoProperties;
import jp.fourthline.mabiicco.midi.IPlayNote;
import jp.fourthline.mabiicco.ui.IMMLManager;
import jp.fourthline.mabiicco.ui.MMLSeqView;
import jp.fourthline.mabiicco.ui.MMLTrackView;
import jp.fourthline.mabiicco.ui.PianoRollView;
import jp.fourthline.mmlTools.MMLBuilder;
import jp.fourthline.mmlTools.MMLEventList;
import jp.fourthline.mmlTools.MMLExceptionList;
import jp.fourthline.mmlTools.MMLNoteEvent;
import jp.fourthline.mmlTools.MMLTrack;
import jp.fourthline.mmlTools.core.MMLException;

public final class MMLEditorTest extends UseLoadingDLS {

	private static boolean activePartSwitch;
	@BeforeClass
	public static void initialize() {
		activePartSwitch = MabiIccoProperties.getInstance().activePartSwitch.get();
	}

	@AfterClass
	public static void cleanup() {
		MabiIccoProperties.getInstance().activePartSwitch.set( activePartSwitch );
	}

	private MMLEditor editor;
	private IMMLManager mmlManager;
	private PianoRollView pianoRollView;
	private int playingNote = -1;

	@Before
	public void initializeObj() throws Exception {
		this.mmlManager = new MMLSeqView(null);
		MMLTrackView.getInstance(0, null, mmlManager).setSelectMMLPartOfIndex(0);
		Field f = MMLSeqView.class.getDeclaredField("pianoRollView");
		f.setAccessible(true);
		JViewport viewport = new JViewport();
		this.pianoRollView = (PianoRollView) f.get(this.mmlManager);
		int height = pianoRollView.getTotalHeight();
		viewport.setBounds(0, 0, 200, height);
		this.pianoRollView.setViewportAndParent(viewport, mmlManager);
		this.editor = new MMLEditor(null, new IPlayNote() {
			@Override
			public void playNote(int note, int velocity) {
				playingNote = note;
			}

			@Override
			public void playNote(int[] note, int velocity) {
				playingNote = note[0];
			}

			@Override
			public void offNote() {
				playingNote = -1;
			}
		}, this.pianoRollView, this.mmlManager);

		editor.setEditStateObserver(new IEditStateObserver() {
			@Override
			public void notifyUpdateEditState() {}
		});
	}

	private EditMode getEditMode() throws Exception {
		Field f = MMLEditor.class.getDeclaredField("editMode");
		f.setAccessible(true);
		return (EditMode) f.get(editor);
	}

	/**
	 * Inserts a note and moves it.
	 * @throws Exception
	 */
	@Test
	public void test_insertMoveNote() throws Exception {
		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();

		assertEquals(0, noteEventList.size());
		assertEquals(-1, playingNote);
		assertEquals(false, editor.hasSelectedNote());

		int note1 = pianoRollView.convertY2Note(200);
		int note2 = pianoRollView.convertY2Note(100);
		long tickOffset1 = 0;
		long tickOffset2 = pianoRollView.convertXtoTick(100);
		tickOffset2 -= ( tickOffset2 % editor.getEditAlign() );
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, 0, 200, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, 100, 100, 1, false);

		// A mouse click puts the note to insert in the selected (candidate) state.
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.INSERT, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note1, playingNote);
		assertEquals(0, noteEventList.size());

		// Mouse release confirms the insertion.
		editor.mouseReleased(mouseEvent1);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(false, editor.hasSelectedNote());
		assertEquals(1, noteEventList.size());
		assertEquals(note1, noteEventList.get(0).getNote());
		assertEquals(tickOffset1, noteEventList.get(0).getTickOffset());
		assertEquals(-1, playingNote);

		// Click the added note.
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.MOVE, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note1, playingNote);
		assertEquals(tickOffset1, noteEventList.get(0).getTickOffset());

		// Move the note.
		editor.mouseDragged(mouseEvent2);
		assertEquals(EditMode.MOVE, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note2, playingNote);
		assertEquals(tickOffset2, noteEventList.get(0).getTickOffset());

		// Mouse release confirms the insertion.
		editor.mouseReleased(mouseEvent2);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(1, noteEventList.size());
		assertEquals(note2, noteEventList.get(0).getNote());
		assertEquals(tickOffset2, noteEventList.get(0).getTickOffset());
		assertEquals(-1, playingNote);
	}

	/**
	 * Selects multiple non-consecutive notes and moves them.
	 * @throws Exception
	 */
	@Test
	public void test_moveSelectedNote() throws Exception {
		mmlManager.getActiveMMLPart().addMMLNoteEvent(new MMLNoteEvent(52, 48, 0));
		mmlManager.getActiveMMLPart().addMMLNoteEvent(new MMLNoteEvent(52, 48, 48));
		mmlManager.getActiveMMLPart().addMMLNoteEvent(new MMLNoteEvent(54, 48, 96+48));
		mmlManager.getActiveMMLPart().addMMLNoteEvent(new MMLNoteEvent(54, 48, 96+96));
		editor.selectAll();
		mmlManager.getActiveMMLPart().addMMLNoteEvent(new MMLNoteEvent(53, 48, 96));

		int x1 = pianoRollView.convertTicktoX(0+1);
		int x2 = pianoRollView.convertTicktoX(96+96+1);
		int y1 = pianoRollView.convertNote2Y(52);
		int y2 = pianoRollView.convertNote2Y(54);
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x1, y1, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x2, y2, 1, false);

		// Move the selected notes
		editor.mousePressed(mouseEvent1);
		editor.mouseDragged(mouseEvent2);
		editor.mouseReleased(mouseEvent2);
		assertEquals(5, mmlManager.getActiveMMLPart().getMMLNoteEventList().size());
		assertEquals("r4f8r8f+8f+8r8g+8g+8", mmlManager.getActiveMMLPart().getInternalMMLString());
	}

	/**
	 * Inserts a note, then cancels.
	 * @throws Exception
	 */
	@Test
	public void test_insertCancel() throws Exception {
		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();

		assertEquals(0, noteEventList.size());
		assertEquals(-1, playingNote);
		assertEquals(false, editor.hasSelectedNote());

		int note1 = pianoRollView.convertY2Note(200);
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, 0, 200, 1, false);
		MouseEvent mouseEvent3 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK | InputEvent.BUTTON3_DOWN_MASK, 0, 200, 1, false);

		// A mouse click puts the note to insert in the selected (candidate) state.
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.INSERT, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note1, playingNote);
		assertEquals(0, noteEventList.size());

		// Cancel.
		editor.mousePressed(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(false, editor.hasSelectedNote());
		assertEquals(0, noteEventList.size());
		assertEquals(-1, playingNote);

		// Mouse release
		editor.mouseReleased(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(false, editor.hasSelectedNote());
		assertEquals(0, noteEventList.size());
		assertEquals(-1, playingNote);
	}

	/**
	 * Moves a note, then cancels
	 * @throws Exception
	 */
	@Test
	public void test_moveNoteCancel() throws Exception {
		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();

		int note1 = pianoRollView.convertY2Note(200);
		int note2 = pianoRollView.convertY2Note(100);
		long tickOffset1 = 0;
		long tickOffset2 = pianoRollView.convertXtoTick(100);
		tickOffset2 -= ( tickOffset2 % editor.getEditAlign() );
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, 0, 200, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, 100, 100, 1, false);
		MouseEvent mouseEvent3 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK | InputEvent.BUTTON3_DOWN_MASK, 100, 100, 1, false);
		noteEventList.add(new MMLNoteEvent(note1, 96, 0));

		// Select the note
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.MOVE, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note1, playingNote);
		assertEquals(tickOffset1, noteEventList.get(0).getTickOffset());

		// Move the note.
		editor.mouseDragged(mouseEvent2);
		assertEquals(EditMode.MOVE, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note2, playingNote);
		assertEquals(tickOffset2, noteEventList.get(0).getTickOffset());

		// Cancel
		editor.mousePressed(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(1, noteEventList.size());
		assertEquals(note1, noteEventList.get(0).getNote());
		assertEquals(tickOffset1, noteEventList.get(0).getTickOffset());
		assertEquals(-1, playingNote);

		// Mouse release
		editor.mouseReleased(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(1, noteEventList.size());
		assertEquals(note1, noteEventList.get(0).getNote());
		assertEquals(tickOffset1, noteEventList.get(0).getTickOffset());
		assertEquals(-1, playingNote);
	}

	/**
	 * Grabs the end of a note and changes its tick.
	 * @throws Exception
	 */
	@Test
	public void test_lengthModify() throws Exception {
		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();

		// Grab the initial note and change it 1/4 -> 1/2.
		int note = 80;
		MMLNoteEvent note1 = new MMLNoteEvent(note, 96, 0);
		MMLNoteEvent note2 = new MMLNoteEvent(note, 96*2, 0);
		noteEventList.add(new MMLNoteEvent(note, 96, 0));

		int y = pianoRollView.convertNote2Y(note);
		int x1 = pianoRollView.convertTicktoX(95);
		int x2 = pianoRollView.convertTicktoX(96*2-1);
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x1, y, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x2, y, 1, false);

		// A mouse click starts the note length change.
		assertEquals(note1.toString(), noteEventList.get(0).toString());
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note, playingNote);
		assertEquals(1, noteEventList.size());

		// Drag to the new position.
		editor.mouseDragged(mouseEvent2);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note, playingNote);
		assertEquals(1, noteEventList.size());

		// Confirm the change.
		editor.mouseReleased(mouseEvent2);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(false, editor.hasSelectedNote());
		assertEquals(-1, playingNote);
		assertEquals(1, noteEventList.size());
		assertEquals(note2.toString(), noteEventList.get(0).toString());
	}

	/**
	 * Grabs the end of a note and changes its tick, then cancels
	 * @throws Exception
	 */
	@Test
	public void test_lengthModifyCancel() throws Exception {
		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();

		// Grab the initial note and change it 1/4 -> 1/2.
		int note = 80;
		MMLNoteEvent note1 = new MMLNoteEvent(note, 96, 0);
		noteEventList.add(new MMLNoteEvent(note, 96, 0));

		int y = pianoRollView.convertNote2Y(note);
		int x1 = pianoRollView.convertTicktoX(95);
		int x2 = pianoRollView.convertTicktoX(96*2-1);
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x1, y, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x2, y, 1, false);
		MouseEvent mouseEvent3 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK | InputEvent.BUTTON3_DOWN_MASK, x1, y, 1, false);

		// A mouse click starts the note length change.
		assertEquals(note1.toString(), noteEventList.get(0).toString());
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note, playingNote);
		assertEquals(1, noteEventList.size());

		// Drag to the new position.
		editor.mouseDragged(mouseEvent2);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note, playingNote);
		assertEquals(1, noteEventList.size());

		// Cancel
		editor.mousePressed(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(false, editor.hasSelectedNote());
		assertEquals(-1, playingNote);
		assertEquals(1, noteEventList.size());
		assertEquals(note1.toString(), noteEventList.get(0).toString());

		// Mouse release
		editor.mouseReleased(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(false, editor.hasSelectedNote());
		assertEquals(-1, playingNote);
		assertEquals(1, noteEventList.size());
		assertEquals(note1.toString(), noteEventList.get(0).toString());
	}

	@Test
	public void test_lengthModifyMulti() throws Exception {
		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();

		noteEventList.add(new MMLNoteEvent(60, 96, 0));
		noteEventList.add(new MMLNoteEvent(62, 48, 384));
		noteEventList.add(new MMLNoteEvent(64, 48, 384+96));
		assertEquals(">c4r2.d8r8e8", mmlManager.getActiveMMLPart().getInternalMMLString());

		int y1 = pianoRollView.convertNote2Y(60);
		int y2 = pianoRollView.convertNote2Y(64);
		int x1 = pianoRollView.convertTicktoX(96-1);
		int x2 = pianoRollView.convertTicktoX(96+48-1);
		int x3 = pianoRollView.convertTicktoX(96+96-1);
		int x4 = pianoRollView.convertTicktoX(96-17);
		int x5 = pianoRollView.convertTicktoX(516-1);
		int x6 = pianoRollView.convertTicktoX(0);

		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x1, y1, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x2, y1, 1, false);
		MouseEvent mouseEvent3 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x3, y1, 1, false);
		MouseEvent mouseEvent4 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK | InputEvent.CTRL_DOWN_MASK, x4, y1, 1, false);
		MouseEvent mouseEvent5 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x5, y2, 1, false);
		MouseEvent mouseEvent6 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x6, y1, 1, false);

		editor.selectAll();
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(60, playingNote);
		editor.mouseDragged(mouseEvent2);
		editor.mouseReleased(mouseEvent2);
		assertEquals(">c4.r2r8d4e4", mmlManager.getActiveMMLPart().getInternalMMLString());

		// When overlapping
		editor.selectAll();
		editor.mousePressed(mouseEvent2);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(60, playingNote);
		editor.mouseDragged(mouseEvent3);
		editor.mouseReleased(mouseEvent3);
		assertEquals(">c2r2d4e4.", mmlManager.getActiveMMLPart().getInternalMMLString());

		// Without alignment
		editor.selectAll();
		editor.mousePressed(mouseEvent3);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(60, playingNote);
		editor.mouseDragged(mouseEvent4);
		editor.mouseReleased(mouseEvent4);
		assertEquals(">c8&c16.r2.r32d64r8r9e16.", mmlManager.getActiveMMLPart().getInternalMMLString());

		// Minimum tick
		editor.selectAll();
		assertEquals(3, mmlManager.getActiveMMLPart().getMMLNoteEventList().size());
		editor.mousePressed(mouseEvent5);
		assertEquals(EditMode.LENGTH, getEditMode());
		assertEquals(64, playingNote);
		editor.mouseDragged(mouseEvent6);
		editor.mouseReleased(mouseEvent6);
		assertEquals(3, mmlManager.getActiveMMLPart().getMMLNoteEventList().size());
		assertEquals(">c64r2r4.r9d64r8r9e64", mmlManager.getActiveMMLPart().getInternalMMLString());
	}

	/**
	 * Area selection.
	 * @throws Exception
	 */
	private void check_areaSelect(int addModifiers, boolean startHasSelectedNote, int startNoteCount) throws Exception {
		MMLEventList eventList = mmlManager.getActiveMMLPart();

		// Area-select only the note1i notes, then cut & paste, copy & paste, delete.
		int note1i = 80;
		int note2i = 40;
		MMLNoteEvent note1 = new MMLNoteEvent(note1i, 96, 0);
		MMLNoteEvent note2 = new MMLNoteEvent(note2i, 96, 96);
		MMLNoteEvent note3 = new MMLNoteEvent(note1i, 96, 96+96);
		eventList.addMMLNoteEvent(note1);
		eventList.addMMLNoteEvent(note2);
		eventList.addMMLNoteEvent(note3);

		int y = pianoRollView.convertNote2Y(note1i);
		int x1 = pianoRollView.convertTicktoX(30);
		int x2 = pianoRollView.convertTicktoX(96+96+30);

		// Right-click.
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON3_DOWN_MASK | addModifiers, x1, y-1, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON3_DOWN_MASK | addModifiers, x2, y+1, 1, false);

		// Right-clicking the area starts the selection.
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.AREA, getEditMode());
		assertEquals(startHasSelectedNote, editor.hasSelectedNote());
		assertEquals(startNoteCount, eventList.getMMLNoteEventList().size());

		// Dragging sets the area.
		editor.mouseDragged(mouseEvent2);
		assertEquals(EditMode.AREA, getEditMode());
		assertEquals(true, editor.hasSelectedNote()); // becomes selected.

		// Mouse release.
		editor.mouseReleased(mouseEvent2);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
	}

	/**
	 * Cut after area selection.
	 * @throws Exception
	 */
	@Test
	public void test_areaSelectCut() throws Exception {
		MMLEventList eventList = mmlManager.getActiveMMLPart();
		// Area selection.
		check_areaSelect(0, false, 3);

		// Cut & paste.
		assertEquals(">>g+4<<<e4>>>g+4", MMLBuilder.create(eventList).toMMLString());
		editor.selectedCut();
		assertEquals("r4<e4", MMLBuilder.create(eventList).toMMLString());
		editor.paste(96+96);
		assertEquals("r4<e4>>>g+4r4g+4", MMLBuilder.create(eventList).toMMLString());
	}

	/**
	 * Copy after area selection.
	 * @throws Exception
	 */
	@Test
	public void test_areaSelectCopy() throws Exception {
		MMLEventList eventList = mmlManager.getActiveMMLPart();
		// Area selection.
		check_areaSelect(0, false, 3);

		// Copy & paste.
		assertEquals(">>g+4<<<e4>>>g+4", MMLBuilder.create(eventList).toMMLString());
		editor.selectedCopy();
		assertEquals(">>g+4<<<e4>>>g+4", MMLBuilder.create(eventList).toMMLString());
		editor.paste(96+96+96);
		assertEquals(">>g+4<<<e4>>>g+4g+4r4g+4", MMLBuilder.create(eventList).toMMLString());
	}

	/**
	 * Delete after area selection.
	 * @throws Exception
	 */
	@Test
	public void test_areaSelectDelete() throws Exception {
		MMLEventList eventList = mmlManager.getActiveMMLPart();
		// Area selection.
		check_areaSelect(0, false, 3);

		// delete.
		assertEquals(">>g+4<<<e4>>>g+4", MMLBuilder.create(eventList).toMMLString());
		editor.selectedDelete();
		assertEquals("r4<e4", MMLBuilder.create(eventList).toMMLString());
	}

	@Test
	public void test_addAreaSelect() throws Exception {
		MMLEventList eventList = mmlManager.getActiveMMLPart();
		eventList.addMMLNoteEvent(new MMLNoteEvent(55, 48, 384));
		editor.selectAll();

		// Area selection.
		check_areaSelect(InputEvent.CTRL_DOWN_MASK, true, 4);
		check_areaSelect(InputEvent.CTRL_DOWN_MASK, true, 4); // check that it didn't multiply

		// delete.
		assertEquals(">>g+4<<<e4>>>g+4r4<<g8", MMLBuilder.create(eventList).toMMLString());
		editor.selectedDelete();
		assertEquals(">>g+4<<<e4>>>g+4", MMLBuilder.create(eventList).toMMLString());
	}

	@Test
	public void test_addAreaSelect2() throws Exception {
		MMLEventList eventList = mmlManager.getActiveMMLPart();
		eventList.addMMLNoteEvent(new MMLNoteEvent(55, 48, 384));
		editor.selectAll();

		// Area selection.
		check_areaSelect(InputEvent.CTRL_DOWN_MASK, true, 4);
		check_areaSelect(InputEvent.CTRL_DOWN_MASK, true, 4); // check that it didn't multiply
		check_areaSelect(InputEvent.CTRL_DOWN_MASK, true, 4); // reselect

		// delete.
		assertEquals(">>g+4<<<e4>>>g+4r4<<g8", MMLBuilder.create(eventList).toMMLString());
		editor.selectedDelete();
		assertEquals("r4<e4", MMLBuilder.create(eventList).toMMLString());
	}

	/**
	 * Selects all. The selection is verified by deleting and checking that the notes are gone.
	 * @throws MMLException
	 */
	@Test
	public void test_selectAll() throws MMLException {
		mmlManager.setMMLselectedTrack(new MMLTrack().setMML("MML@ccc,ddd,eee"));
		editor.selectAll();
		editor.selectedDelete();
		int index = mmlManager.getActiveTrackIndex();
		assertEquals("MML@<>,ddd,eee;", mmlManager.getMMLScore().getTrack(index).getOriginalMML());
	}

	/**
	 * @param mml input MML
	 * @param expect expected MML
	 * @param mode change mode
	 * @param select use the selected notes
	 * @throws Exception
	 */
	private void check_changePart(String mml, String expect, MMLEditor.ChangePartAction mode, boolean select) throws Exception {
		MMLTrack track = new MMLTrack().setMML(mml);
		mmlManager.setMMLselectedTrack(track);
		MMLEventList from = track.getMMLEventAtIndex(0);
		MMLEventList to = track.getMMLEventAtIndex(2);

		if (select) {
			for (var i : List.of(0, 2)) {
				// select
				MMLNoteEvent note = new MMLEventList("ccc").getMMLNoteEventList().get(i);

				int y = pianoRollView.convertNote2Y( note.getNote());
				int x = pianoRollView.convertTicktoX( note.getTickOffset() );
				MouseEvent e = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK | InputEvent.CTRL_DOWN_MASK, x+1, y+1, 1, false);

				editor.mousePressed(e);
				assertEquals(EditMode.SELECT, getEditMode());
				editor.mouseReleased(e);
				assertEquals(EditMode.SELECT, getEditMode());
			}
		}

		editor.changePart(from, to, select, mode);
		mmlManager.updateActivePart(true);
		assertEquals(expect, track.getOriginalMML());
	}

	/**
	 * Swap whole parts.
	 * @throws Exception
	 */
	@Test
	public void test_changePartSwap() throws Exception {
		String mml =    "MML@ccc,ddd,eee;";
		String expect = "MML@eee,ddd,ccc;";
		check_changePart(mml, expect, MMLEditor.ChangePartAction.SWAP, false);
	}

	/**
	 * Move whole parts.
	 * @throws Exception
	 */
	@Test
	public void test_changePartMove() throws Exception {
		String mml =    "MML@ccc,ddd,eee;";
		String expect = "MML@<>,ddd,ccc;";
		check_changePart(mml, expect, MMLEditor.ChangePartAction.MOVE, false);
	}

	/**
	 * Copy whole parts
	 * @throws Exception
	 */
	@Test
	public void test_changePartCopy() throws Exception {
		String mml =    "MML@ccc,ddd,eee;";
		String expect = "MML@ccc,ddd,ccc;";
		check_changePart(mml, expect, MMLEditor.ChangePartAction.COPY, false);
	}

	/**
	 * Swap the selected section. (The range from the first to the last selected note)
	 * @throws Exception
	 */
	@Test
	public void test_changePartSelectedSwap() throws Exception {
		String mml =    "MML@ccc,ddd,eee;";
		String expect = "MML@eee,ddd,ccc;";
		check_changePart(mml, expect, MMLEditor.ChangePartAction.SWAP, true);
	}

	/**
	 * Move the selected section. (The range from the first to the last selected note)
	 * @throws Exception
	 */
	@Test
	public void test_changePartSelectedMove() throws Exception {
		String mml =    "MML@ccc,ddd,eee;";
		String expect = "MML@<>,ddd,ccc;";
		check_changePart(mml, expect, MMLEditor.ChangePartAction.MOVE, true);
	}

	/**
	 * Copy the selected section. (The range from the first to the last selected note)
	 * @throws Exception
	 */
	@Test
	public void test_changePartSelectedCopy() throws Exception {
		String mml =    "MML@ccc,ddd,eee;";
		String expect = "MML@ccc,ddd,ccc;";
		check_changePart(mml, expect, MMLEditor.ChangePartAction.COPY, true);
	}

	/**
	 * Multi-select with Shift, then Delete.
	 */
	@Test
	public void test_shiftSelectAndDelete() {
		MMLTrack track = new MMLTrack().setMML("MML@ccddeeff;");
		mmlManager.setMMLselectedTrack(track);

		// select
		MMLNoteEvent note1 = track.getMMLEventAtIndex(0).getMMLNoteEventList().get(2);
		MMLNoteEvent note2 = track.getMMLEventAtIndex(0).getMMLNoteEventList().get(5);
		int y1 = pianoRollView.convertNote2Y( note1.getNote());
		int y2 = pianoRollView.convertNote2Y( note2.getNote());
		int x1 = pianoRollView.convertTicktoX( note1.getTickOffset() );
		int x2 = pianoRollView.convertTicktoX( note2.getTickOffset() );
		MouseEvent e1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x1+1, y1+1, 1, false);
		MouseEvent e2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK | InputEvent.SHIFT_DOWN_MASK, x2+1, y2+1, 1, false);

		editor.mousePressed(e1);
		editor.mouseReleased(e1);
		editor.mousePressed(e2);
		editor.mouseReleased(e2);
		editor.selectedDelete();

		assertEquals("MML@ccr1ff,,;", track.getOriginalMML());
	}

	/**
	 * Selects another part on click.
	 */
	@Test
	public void test_selectOtherPartMode() {
		MMLTrack track = new MMLTrack().setMML("MML@,ccc;");
		mmlManager.setMMLselectedTrack(track);
		MabiIccoProperties.getInstance().activePartSwitch.set(true);

		// select
		MMLNoteEvent note1 = track.getMMLEventAtIndex(1).getMMLNoteEventList().get(2);
		int y1 = pianoRollView.convertNote2Y( note1.getNote());
		int x1 = pianoRollView.convertTicktoX( note1.getTickOffset() );
		MouseEvent e1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x1+1, y1+1, 1, false);

		// Melody part.
		assertTrue(track.getMMLEventAtIndex(0) == mmlManager.getActiveMMLPart());

		editor.mousePressed(e1);
		editor.mouseReleased(e1);

		// Harmony part.
		assertTrue(track.getMMLEventAtIndex(1) == mmlManager.getActiveMMLPart());
	}

	/**
	 * Right-clicks, runs the given action, then tests the resulting MML.
	 * @param input
	 * @param expect
	 * @param selectIndex1 index of the note to right-click
	 * @param selectIndex2 if different from index1, an area selection is made. The notes must have the same pitch.
	 * @param r
	 */
	private void checkOneSelectActionButton3(String input, String expect, int selectIndex1, int selectIndex2, Runnable r) {
		MMLTrack track = new MMLTrack().setMML(input);
		mmlManager.setMMLselectedTrack(track);

		// select
		MMLNoteEvent note1 = track.getMMLEventAtIndex(0).getMMLNoteEventList().get(selectIndex1);
		int y1 = pianoRollView.convertNote2Y( note1.getNote() );
		int x1 = pianoRollView.convertTicktoX( note1.getTickOffset() );
		MouseEvent e1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON3_DOWN_MASK, x1+1, y1+1, 1, false);

		MMLNoteEvent note2 = track.getMMLEventAtIndex(0).getMMLNoteEventList().get(selectIndex2);
		int y2 = pianoRollView.convertNote2Y( note2.getNote() );
		int x2 = pianoRollView.convertTicktoX( note2.getTickOffset() );
		MouseEvent e2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON3_DOWN_MASK, x2+1, y2-1, 1, false);

		if (selectIndex1 == selectIndex2) {
			editor.mousePressed(e1);
			editor.mouseReleased(e1);
		} else {
			editor.mousePressed(e2);
			editor.mouseDragged(e1);
			editor.mouseReleased(e1);
		}

		r.run();

		assertEquals(expect, track.getOriginalMML());
	}

	@Test
	public void test_selectPreviousAll() {
		checkOneSelectActionButton3("MML@aabebaa;", "MML@r1baa,,;", 3, 3, () -> {
			editor.selectPreviousAll();
			editor.selectedDelete();
		});
	}

	@Test
	public void test_selectAfterAll() {
		checkOneSelectActionButton3("MML@aabebaa;", "MML@aab,,;", 3, 3, () -> {
			editor.selectAfterAll();
			editor.selectedDelete();
		});
	}

	@Test
	public void test_remoteRestsBetweenNotes1() {
		// Remove rests between consecutive notes
		checkOneSelectActionButton3("MML@arara;", "MML@a2a2a,,;", 0, 2, () -> {
			boolean b = editor.hasSelectedMultipleConsecutiveNotes();
			assertEquals(true, b);
			editor.removeRestsBetweenNotes();
		});
	}

	@Test
	public void test_remoteRestsBetweenNotes2() {
		// Not consecutive
		checkOneSelectActionButton3("MML@ardra;", "MML@ardra,,;", 0, 2, () -> {
			boolean b = editor.hasSelectedMultipleConsecutiveNotes();
			assertEquals(false, b);
			editor.removeRestsBetweenNotes();
		});
	}

	@Test
	public void test_remoteRestsBetweenNotes3() {
		// Remove rests between consecutive notes 2
		checkOneSelectActionButton3("MML@reerererereerere,,;", "MML@ree2e2e2e2ee2ere,,;", 1, 7, () -> {
			boolean b = editor.hasSelectedMultipleConsecutiveNotes();
			assertEquals(true, b);
			editor.removeRestsBetweenNotes();
		});
	}

	@Test
	public void test_octaveUp() {
		String input = "MML@ccc";
		String expect = "MML@o8ccc,,;";
		MMLTrack track = new MMLTrack().setMML(input);
		mmlManager.setMMLselectedTrack(track);
		editor.selectAll();
		editor.octaveUp();
		editor.octaveUp();
		editor.octaveUp();
		editor.octaveUp();
		editor.octaveUp();
		editor.octaveUp();
		assertEquals(expect, track.getOriginalMML());
	}

	@Test
	public void test_octaveDown() {
		String input = "MML@bbb";
		String expect = "MML@o0c-c-c-,,;";
		MMLTrack track = new MMLTrack().setMML(input);
		mmlManager.setMMLselectedTrack(track);
		editor.selectAll();
		editor.octaveDown();
		editor.octaveDown();
		editor.octaveDown();
		editor.octaveDown();
		editor.octaveDown();
		editor.octaveDown();
		assertEquals(expect, track.getOriginalMML());
	}

	@Test
	public void test_convertTuplet1() {
		String input = "MML@r1l8crcc";
		String expect = "MML@r1l6ccc,,;";
		MMLTrack track = new MMLTrack().setMML(input);
		mmlManager.setMMLselectedTrack(track);
		editor.selectAll();
		editor.convertTuplet();
		assertEquals(expect, track.getOriginalMML());
	}

	@Test
	public void test_convertTuplet2() {
		String input = "MML@r1l8crcccccc";
		String expect = "MML@r1c7c8l54&cc8&cc8&cc8&cc8&cc8&c,,;";
		MMLTrack track = new MMLTrack().setMML(input);
		mmlManager.setMMLselectedTrack(track);
		editor.selectAll();
		editor.convertTuplet();
		assertEquals(expect, track.getOriginalMML());
	}

	/**
	 * Out-of-range operations
	 * @throws Exception
	 */
	@Test
	public void test_outView() throws Exception {
		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();
		int y = pianoRollView.getTotalHeight() + 1;
		assertEquals(873, y);

		assertEquals(0, noteEventList.size());
		assertEquals(-1, playingNote);
		assertEquals(false, editor.hasSelectedNote());

		int note1 = pianoRollView.convertY2Note(200);
		int note2 = pianoRollView.convertY2Note(y);
		long tickOffset1 = 0;
		long tickOffset2 = pianoRollView.convertXtoTick(100);
		tickOffset2 -= ( tickOffset2 % editor.getEditAlign() );
		MouseEvent mouseEvent1 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, 0, 200, 1, false);
		MouseEvent mouseEvent2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, 0, y, 1, false);
		MouseEvent mouseEvent3 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON3_DOWN_MASK, 0, y, 1, false);

		// A mouse click puts the note to insert in the selected (candidate) state.
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mousePressed(mouseEvent1);
		assertEquals(EditMode.INSERT, getEditMode());
		assertEquals(true, editor.hasSelectedNote());
		assertEquals(note1, playingNote);
		assertEquals(0, noteEventList.size());

		// Out-of-range mouse drag and confirm
		editor.mouseDragged(mouseEvent2);
		editor.mouseReleased(mouseEvent2);
		assertEquals(EditMode.SELECT, getEditMode());
		assertEquals(false, editor.hasSelectedNote());
		assertEquals(1, noteEventList.size());
		assertEquals(note2, noteEventList.get(0).getNote());
		assertEquals(tickOffset1, noteEventList.get(0).getTickOffset());
		assertEquals(-1, playingNote);
		assertTrue(editor.onExistNote(new Point(0, 872)));
		assertFalse(editor.onExistNote(new Point(0, 873)));

		// Out-of-range mouse click
		editor.mousePressed(mouseEvent2);
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mouseReleased(mouseEvent2);
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mousePressed(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
		editor.mouseReleased(mouseEvent3);
		assertEquals(EditMode.SELECT, getEditMode());
	}

	@Test
	public void test_split() throws MMLExceptionList {
		editor.changeEditTool(EditTool.SPLIT);

		var offset = List.of(96, 384, 384+96);
		var expect = List.of("r4>v12c1", "r4>v12c2.c4", "r4>v12c1");
		for (int i = 0; i < offset.size(); i++) {
			List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();
			noteEventList.clear();
			noteEventList.add(new MMLNoteEvent(60, 384, 96, 12));
			assertEquals("r4>v12c1", mmlManager.getActiveMMLPart().getInternalMMLString());

			int x = pianoRollView.convertTicktoX(offset.get(i));
			int y = pianoRollView.convertNote2Y(60);
			int y2 = pianoRollView.convertNote2Y(59);

			MouseEvent e = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x, y, 1, false);
			MouseEvent e2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x, y2, 1, false);
			// Clicking off a note changes nothing
			editor.mousePressed(e2);
			editor.mouseReleased(e2);
			assertEquals("r4>v12c1", mmlManager.getActiveMMLPart().getInternalMMLString());

			editor.mousePressed(e);
			editor.mouseReleased(e);
			assertEquals(expect.get(i), mmlManager.getActiveMMLPart().getInternalMMLString());
		}

		editor.changeEditTool(EditTool.NORMAL);
	}

	@Test
	public void test_glue() throws MMLExceptionList {
		editor.changeEditTool(EditTool.GLUE);

		List<MMLNoteEvent> noteEventList = mmlManager.getActiveMMLPart().getMMLNoteEventList();

		noteEventList.add(new MMLNoteEvent(60, 6, 96, 12));
		noteEventList.add(new MMLNoteEvent(60, 6, 384+6, 10));
		noteEventList.add(new MMLNoteEvent(60, 6, 384+96+12, 7));
		noteEventList.add(new MMLNoteEvent(60, 6, 384+96+12+6, 2));
		noteEventList.add(new MMLNoteEvent(59, 6, 384+96+12+6+6, 4));
		noteEventList.add(new MMLNoteEvent(60, 6, 384+96+12+6+6+6, 6));
		assertEquals("r4>v12c64r2.v10c64r4v7c64v2c64<v4b64>v6c64", mmlManager.getActiveMMLPart().getInternalMMLString());

		int x = pianoRollView.convertTicktoX(96);
		int y = pianoRollView.convertNote2Y(60);
		int y2 = pianoRollView.convertNote2Y(59);

		MouseEvent e = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x, y, 1, false);
		MouseEvent e2 = new MouseEvent(pianoRollView, 0, 0, InputEvent.BUTTON1_DOWN_MASK, x, y2, 1, false);
		editor.mousePressed(e);
		editor.mouseReleased(e);
		assertEquals("r4>v12c2.&c32r4v7c64v2c64<v4b64>v6c64", mmlManager.getActiveMMLPart().getInternalMMLString());

		// Clicking off a note changes nothing
		editor.mousePressed(e2);
		editor.mouseReleased(e2);
		assertEquals("r4>v12c2.&c32r4v7c64v2c64<v4b64>v6c64", mmlManager.getActiveMMLPart().getInternalMMLString());

		editor.mousePressed(e);
		editor.mouseReleased(e);
		assertEquals("r4>v12c1&c21v2c64<v4b64>v6c64", mmlManager.getActiveMMLPart().getInternalMMLString());

		editor.mousePressed(e);
		editor.mouseReleased(e);
		assertEquals("r4>v12c1&c16<v4b64>v6c64", mmlManager.getActiveMMLPart().getInternalMMLString());

		editor.mousePressed(e);
		editor.mouseReleased(e);
		assertEquals("r4>v12c1&c16<v4b64>v6c64", mmlManager.getActiveMMLPart().getInternalMMLString());

		editor.changeEditTool(EditTool.NORMAL);
	}
}
