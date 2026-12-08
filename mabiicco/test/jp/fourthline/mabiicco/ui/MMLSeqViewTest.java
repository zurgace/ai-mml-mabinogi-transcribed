/*
 * Copyright (C) 2015-2024 たんらる
 */

package jp.fourthline.mabiicco.ui;


import java.awt.Dimension;
import java.awt.event.MouseEvent;
import java.awt.image.BufferedImage;
import java.lang.reflect.Field;
import java.util.stream.Stream;

import javax.swing.JTabbedPane;
import javax.swing.JViewport;

import static org.junit.Assert.*;

import org.junit.After;
import org.junit.AfterClass;
import org.junit.Before;
import org.junit.BeforeClass;
import org.junit.Test;

import jp.fourthline.UseLoadingDLS;
import jp.fourthline.mabiicco.MabiIcco;
import jp.fourthline.mabiicco.MabiIccoProperties;
import jp.fourthline.mabiicco.midi.InstType;
import jp.fourthline.mabiicco.midi.MabiDLS;
import jp.fourthline.mmlTools.MMLEventList;
import jp.fourthline.mmlTools.MMLNoteEvent;
import jp.fourthline.mmlTools.MMLScore;
import jp.fourthline.mmlTools.MMLTrack;
import jp.fourthline.mmlTools.Marker;
import jp.fourthline.mmlTools.TimeSignature;
import jp.fourthline.mmlTools.core.MMLException;

public final class MMLSeqViewTest extends UseLoadingDLS {

	private static boolean viewMarker;
	@BeforeClass
	public static void initialize() {
		viewMarker = MabiIccoProperties.getInstance().enableViewMarker.get();
		MabiIccoProperties.getInstance().enableViewMarker.set(true);
	}

	@AfterClass
	public static void cleanup() {
		MabiIccoProperties.getInstance().enableViewMarker.set(viewMarker);
		MabiDLS.getInstance().allNoteOff();
	}

	private MMLSeqView obj;

	@Before
	public void initilizeObj() {
		obj = new MMLSeqView(null);
	}

	@Before @After
	public void initMute() {
		for (int i = 0; i < MMLScore.MAX_TRACK; i++) {
			MabiDLS.getInstance().setMute(i, false);
		}
	}

	private Object getField(String fieldName) throws Exception {
		Field f = MMLSeqView.class.getDeclaredField(fieldName);
		f.setAccessible(true);
		return f.get(obj);
	}

	@Test
	public void testUndoRedo() {
		MMLScore score = new MMLScore();

		// Generate rank 9 MML.
		StringBuilder sb = new StringBuilder("MML@");
		String rank9 = "Rank 9 ( 800, 0, 0 )";
		String rank1 = "Rank 1 ( 1200, 0, 0 )";
		Stream.iterate(0, i -> i++).limit(800).forEach(t -> sb.append('a'));
		score.addTrack(new MMLTrack().setMML( sb.toString() ));
		obj.setMMLScore(score);
		assertEquals(1, obj.getMMLScore().getTrackCount());

		// redo and undo are disabled.
		assertEquals(false, obj.getFileState().canRedo());
		assertEquals(false, obj.getFileState().canUndo());
		assertEquals(false, obj.getFileState().isModified());

		// Before generate, the rank is shown as *Rank.
		assertEquals("*"+rank9, obj.getSelectedTrack().mmlRankFormat());
		obj.updateActivePart(false);

		// updateActivePart without generate.
		assertEquals("*"+rank9, obj.getSelectedTrack().mmlRankFormat());

		// updateActivePart with generate.
		obj.updateActivePart(true);
		assertEquals(rank9, obj.getSelectedTrack().mmlRankFormat());

		// redo and undo are disabled.
		assertEquals(false, obj.getFileState().canRedo());
		assertEquals(false, obj.getFileState().canUndo());
		assertEquals(false, obj.getFileState().isModified());

		// Add a track.
		Stream.iterate(0, i -> i++).limit(400).forEach(t -> sb.append('a'));
		obj.addMMLTrack(new MMLTrack().setMML( sb.toString() ));
		assertEquals(2, obj.getMMLScore().getTrackCount());
		obj.updateActivePart(true);

		// undo is enabled.
		assertEquals(false, obj.getFileState().canRedo());
		assertEquals(true, obj.getFileState().canUndo());
		assertEquals(true, obj.getFileState().isModified());

		// Run undo.
		obj.undo();
		assertEquals(true, obj.getFileState().canRedo());
		assertEquals(false, obj.getFileState().canUndo());
		assertEquals(false, obj.getFileState().isModified());
		assertEquals(1, obj.getMMLScore().getTrackCount());

		// Rank notation after generate.
		assertEquals(rank9, obj.getSelectedTrack().mmlRankFormat());
		obj.updateActivePart(true);
		String recoveryData = obj.getRecoveryData();

		// Run redo.
		obj.redo();
		assertEquals(false, obj.getFileState().canRedo());
		assertEquals(true, obj.getFileState().canUndo());
		assertEquals(true, obj.getFileState().isModified());
		assertEquals(2, obj.getMMLScore().getTrackCount());

		// Select the next track.
		obj.switchTrack(true);
		// Rank notation after generate.
		assertEquals(rank1, obj.getSelectedTrack().mmlRankFormat());

		// Recover to the rank 9 data.
		System.out.println(recoveryData);
		obj.recovery(recoveryData);
		System.out.println(obj.getRecoveryData());
		obj.updateActivePart(true);
		System.out.println(recoveryData);
		System.out.println(obj.getRecoveryData());
		assertEquals(1, obj.getMMLScore().getTrackCount());
		assertEquals(rank9, obj.getSelectedTrack().mmlRankFormat());
		assertEquals(recoveryData, obj.getRecoveryData());
	}

	@Test
	public void testAddRemoveTrack() {
		assertEquals(1, obj.getMMLScore().getTrackCount());

		// Add a track.
		obj.addMMLTrack(null);
		assertEquals(2, obj.getMMLScore().getTrackCount());
		assertEquals("Track2", obj.getSelectedTrack().getTrackName());

		// Add 21.
		Stream.iterate(0, i -> i++).limit(21).forEach(t -> {
			obj.addMMLTrack(null);
		});
		assertEquals(15+8, obj.getMMLScore().getTrackCount());
		assertEquals("Track23", obj.getSelectedTrack().getTrackName());

		// Maximum
		obj.addMMLTrack(null);
		assertEquals(24, obj.getMMLScore().getTrackCount());
		assertEquals("Track24", obj.getSelectedTrack().getTrackName());

		// Doesn't increase.
		obj.addMMLTrack(null);
		assertEquals(24, obj.getMMLScore().getTrackCount());
		assertEquals("Track24", obj.getSelectedTrack().getTrackName());

		// Remove 22.
		Stream.iterate(0, i -> i++).limit(22).forEach(t -> {
			obj.removeMMLTrack();
		});
		assertEquals(2, obj.getMMLScore().getTrackCount());
		assertEquals("Track2", obj.getSelectedTrack().getTrackName());

		// Add.
		obj.addMMLTrack(null);
		assertEquals(3, obj.getMMLScore().getTrackCount());
		assertEquals("Track3", obj.getSelectedTrack().getTrackName());

		// Minimum
		obj.removeMMLTrack();
		obj.removeMMLTrack();
		assertEquals(1, obj.getMMLScore().getTrackCount());
		assertEquals("Track1", obj.getSelectedTrack().getTrackName());

		// Doesn't decrease.
		obj.removeMMLTrack();
		assertEquals(1, obj.getMMLScore().getTrackCount());
		assertEquals("Track1", obj.getSelectedTrack().getTrackName());
	}

	@Test
	public void testMute() {
		assertEquals(1, obj.getMMLScore().getTrackCount());

		// Add a track.
		obj.addMMLTrack(null);
		obj.addMMLTrack(null);
		obj.addMMLTrack(null);
		assertEquals(4, obj.getMMLScore().getTrackCount());

		// Mute Track 3.
		MabiDLS.getInstance().toggleMute(2);
		assertEquals(false, MabiDLS.getInstance().getMute(0));
		assertEquals(false, MabiDLS.getInstance().getMute(1));
		assertEquals(true,  MabiDLS.getInstance().getMute(2));
		assertEquals(false, MabiDLS.getInstance().getMute(3));

		// Select Track 2.
		obj.switchTrack(false);
		obj.switchTrack(false);
		assertEquals("Track2", obj.getSelectedTrack().getTrackName());

		// Remove the track.
		obj.removeMMLTrack();

		// Track 2 is muted, Track 3 is unmuted.
		assertEquals(false, MabiDLS.getInstance().getMute(0));
		assertEquals(true,  MabiDLS.getInstance().getMute(1));
		assertEquals(false, MabiDLS.getInstance().getMute(2));
		assertEquals(false, MabiDLS.getInstance().getMute(3));

		// A new track is unmuted.
		MabiDLS.getInstance().toggleMute(3);
		assertEquals(true, MabiDLS.getInstance().getMute(3));
		obj.addMMLTrack(null);
		assertEquals(false, MabiDLS.getInstance().getMute(3));
	}

	@Test
	public void test_setMMLselectedTrack() {
		MMLScore score = new MMLScore();
		score.addTrack(new MMLTrack().setMML("MML@ct150cc"));
		obj.setMMLScore(score);
		assertEquals(1, obj.getMMLScore().getTrackCount());
		assertEquals(150, obj.getMMLScore().getTempoOnTick(96));

		// Check that the t150 tempo has been cleared.
		obj.setMMLselectedTrack(new MMLTrack().setMML("MML@t130ccc"));
		assertEquals(1, obj.getMMLScore().getTrackCount());
		assertEquals(130, obj.getMMLScore().getTempoOnTick(96));
	}

	private void check_nextStepTime(MMLSeqView obj, int time) {
		int tick = 96 * time;
		assertEquals(0, obj.getEditSequencePosition());
		obj.nextStepTimeTo(true);
		assertEquals(tick, obj.getEditSequencePosition());
		obj.nextStepTimeTo(true);

		// Overflow allowed on the right.
		assertEquals(tick*2, obj.getEditSequencePosition());
		obj.nextStepTimeTo(false);
		assertEquals(tick, obj.getEditSequencePosition());
		obj.nextStepTimeTo(false);
		assertEquals(0, obj.getEditSequencePosition());

		// 0 is the minimum.
		obj.nextStepTimeTo(false);
		assertEquals(0, obj.getEditSequencePosition());
	}

	@Test
	public void test_nextStepTimeTo() {
		// 4/4
		obj.setMMLselectedTrack(new MMLTrack().setMML("MML@c1"));
		check_nextStepTime(obj, 4);

		// 3/4
		obj.getMMLScore().setTimeCountOnly(3);
		check_nextStepTime(obj, 3);
	}

	@Test
	public void test_addRemoveTicks() throws MMLException {
		var score = obj.getMMLScore();
		obj.setMMLselectedTrack(new MMLTrack().setMML("MML@cccc,dddd,eeee,ffff;"));
		obj.addMMLTrack(new MMLTrack().setMML("MML@gggg,aaaa,bbbb,>cccc;"));
		score.addTimeSignature(new TimeSignature(score, score.getMeasureTick(), 3, 4));
		assertEquals(96*4, obj.getMMLScore().getTotalTickLength());
		assertEquals("[384=3/4]", score.getTimeSignatureList().toString());

		// Add one beat at the 2nd beat.
		obj.getMMLScore().setTimeCountOnly(2);
		assertEquals("[192=3/4]", score.getTimeSignatureList().toString());
		obj.nextStepTimeTo(true);
		obj.addTicks(false);
		assertEquals("MML@ccrcc,ddrdd,eeree,ffrff;", obj.getMMLScore().getTrack(0).getOriginalMML());
		assertEquals("MML@ggrgg,aaraa,bbrbb,>ccrcc;", obj.getMMLScore().getTrack(1).getOriginalMML());
		assertEquals(96*5, obj.getMMLScore().getTotalTickLength());
		assertEquals("[192=3/4]", score.getTimeSignatureList().toString());

		// Remove the first beat.
		obj.nextStepTimeTo(false);
		obj.removeTicks(false);
		assertEquals("MML@crcc,drdd,eree,frff;", obj.getMMLScore().getTrack(0).getOriginalMML());
		assertEquals("MML@grgg,araa,brbb,>crcc;", obj.getMMLScore().getTrack(1).getOriginalMML());
		assertEquals(96*4, obj.getMMLScore().getTotalTickLength());
		assertEquals("[192=3/4]", score.getTimeSignatureList().toString());

		// Add one measure at the start.
		obj.addTicks(true);
		assertEquals("[384=3/4]", score.getTimeSignatureList().toString());

		// Remove the 3rd measure.
		obj.nextStepTimeTo(true);
		obj.nextStepTimeTo(true);
		obj.removeTicks(true);
		assertEquals("[384=3/4]", score.getTimeSignatureList().toString());
	}

	private void checkImage(PianoRollView view, String filename) throws Exception {
		JViewport viewport = new JViewport();
		int width = view.convertTicktoX( obj.getMMLScore().getTotalTickLength() );
		int height = view.getTotalHeight();
		viewport.setExtentSize(new Dimension(width, height));

		// Create the PianoRollView image.
		BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_ARGB);
		view.setSize(width, height);
		view.setViewportAndParent(viewport, obj);
		view.paintComponent(image.getGraphics());
		assertImage(fileSelect(filename+"_pianoRoll.png"), image);

		// Create the ColumnPanel image.
		ColumnPanel columnView = (ColumnPanel) getField("columnView");
		BufferedImage image2 = new BufferedImage(width, columnView.getPreferredSize().height, BufferedImage.TYPE_INT_ARGB);
		columnView.setSize(width, columnView.getPreferredSize().height);
		columnView.paintComponent(image2.getGraphics());
		assertImage(fileSelect(filename+"_column.png"), image2);

		// Create the KeyboardView image.
		KeyboardView keyboardView = (KeyboardView) getField("keyboardView");
		keyboardView.playNote(80, 11);
		BufferedImage image3 = new BufferedImage(keyboardView.getPreferredSize().width, height, BufferedImage.TYPE_INT_ARGB);
		keyboardView.paintComponent(image3.getGraphics());
		keyboardView.offNote();
		assertImage(fileSelect(filename+"_keyboard.png"), image3);
	}

	@Test
	public void test_pianoRollView() throws Exception {
		PianoRollView view = (PianoRollView) getField("pianoRollView");
		ColumnPanel columnView = (ColumnPanel) getField("columnView");
		obj.setMMLselectedTrack(new MMLTrack().setMML("MML@t160l1cccc,l1dddd,l1eeee,l1ffff;"));
		obj.addMMLTrack(new MMLTrack().setMML("MML@>l1cccc,>l1dddd,>l1eeee,>l1ffff;"));
		obj.addMMLTrack(new MMLTrack().setMML("MML@<l1cccc,<l1dddd,<l1eeee,<l1ffff;"));

		obj.getMMLScore().getMarkerList().add(new Marker("Marker", 96*3));
		obj.getMMLScore().getTimeSignatureList().add(new TimeSignature(obj.getMMLScore(), 384, 6, 8));
		obj.getMMLScore().getTimeSignatureList().add(new TimeSignature(obj.getMMLScore(), 672, 3, 4));

		// Zoom in
		assertEquals(6.0, view.getWideScale(), 0.001);
		Stream.of(6.0, 5.0, 4.0, 3.0, 2.0, 1.5, 1.0, 0.75, 0.5, 0.375, 0.25, 0.1) .forEach(t -> {
			assertEquals(t.doubleValue(), view.getWideScale(), 0.001);
			obj.getPianoRollScaler().expandPianoViewWide(0);
		});
		assertEquals(0.1, view.getWideScale(), 0.001);
		checkImage(view, "sample1");

		// Zoom out
		columnView.PaintOnTarget(1152);
		columnView.mousePressed(new MouseEvent(columnView, MouseEvent.MOUSE_PRESSED, 0, 0, 3840, 10, 0, 0, 1, false, MouseEvent.BUTTON1));
		Stream.of(0.1, 0.25, 0.375, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0) .forEach(t -> {
			assertEquals(t.doubleValue(), view.getWideScale(), 0.001);
			obj.getPianoRollScaler().reducePianoViewWide(0);
		});
		assertEquals(6.0, view.getWideScale(), 0.001);
		checkImage(view, "sample2");
	}

	/**
	 * Can't be edited, so it is REVERTed.
	 */
	@Test
	public void test_editRevert() {
		obj.getActiveMMLPart().addMMLNoteEvent(new MMLNoteEvent(10, 1, 0));
		assertFalse(obj.getFileState().isModified());
		assertEquals(1, obj.getActiveMMLPart().getMMLNoteEventList().size());
		obj.updateActivePart(true);
		assertEquals(0, obj.getActiveMMLPart().getMMLNoteEventList().size());
		assertFalse(obj.getFileState().isModified());
	}

	/**
	 * Changing the instrument.
	 */
	@Test
	public void test_updateActiveTrackProgram() {
		assertFalse(obj.getFileState().isModified());
		obj.updateActiveTrackProgram(obj.getActiveTrackIndex(), obj.getActivePartProgram()+1, 0);
		assertTrue(obj.getFileState().isModified());
	}

	/**
	 * Checks the ActiveTrack after running an arbitrary func.
	 */
	private class TP1 {
		private final Runnable func;
		private final int track;
		private final int part;
		/**
		 * @param func what to run.
		 * @param track expected track index after running func.
		 * @param part expected part index after running func.
		 */
		private TP1(Runnable func, int track, int part) {
			this.func = func;
			this.track = track;
			this.part = part;
		}
		private void check() {
			func.run();
			MMLEventList expect = obj.getMMLScore().getTrack(track).getMMLEventAtIndex(part);
			MMLEventList actual = obj.getActiveMMLPart();
			System.out.println(track+" "+part+" "+expect+" <=> "+actual);
			assertSame( expect, actual );
		}
	}

	@Test
	public void test_switchTrack() {
		obj.setMMLselectedTrack(new MMLTrack().setMML("MML@c"));
		obj.addMMLTrack(new MMLTrack().setMML("MML@d"));
		obj.addMMLTrack(new MMLTrack().setMML("MML@e"));
		Runnable toNext = () -> obj.switchTrack(true);
		Runnable toPrev = () -> obj.switchTrack(false);

		Stream.of(
				new TP1(toNext, 0, 0),
				new TP1(toPrev, 2, 0),
				new TP1(toPrev, 1, 0),
				new TP1(toPrev, 0, 0),
				new TP1(toNext, 1, 0),
				new TP1(toNext, 2, 0),
				new TP1(toNext, 0, 0)).forEach(t -> t.check());
	}

	@Test
	public void test_switchMMLPart() {
		obj.setMMLselectedTrack(new MMLTrack().setMML("MML@a,b,c,d"));
		obj.addMMLTrack(null);
		obj.addMMLTrack(new MMLTrack().setMML("MML@e,f,g,a"));
		Runnable toNext = () -> obj.switchMMLPart(true);
		Runnable toPrev = () -> obj.switchMMLPart(false);

		Stream.of(
				new TP1(toNext, 2, 1),
				new TP1(toNext, 2, 2),
				new TP1(toNext, 2, 0),
				new TP1(toPrev, 2, 2),
				new TP1(toPrev, 2, 1),
				new TP1(toPrev, 2, 0)).forEach(t -> t.check());

		// Chorus part enabled.
		obj.updateActiveTrackProgram(obj.getActiveTrackIndex(), 1, 100);
		obj.updateActivePart(true);
		Stream.of(
				new TP1(toNext, 2, 1),
				new TP1(toNext, 2, 2),
				new TP1(toNext, 2, 3),
				new TP1(toNext, 2, 0)).forEach(t -> t.check());

		// Percussion & chorus
		obj.updateActiveTrackProgram(obj.getActiveTrackIndex(), 66, 100);
		obj.updateActivePart(true);
		Stream.of(
				new TP1(toNext, 2, 3),
				new TP1(toNext, 2, 0),
				new TP1(toNext, 2, 3),
				new TP1(toNext, 2, 0),
				new TP1(toPrev, 2, 3),
				new TP1(toPrev, 2, 0),
				new TP1(toPrev, 2, 3),
				new TP1(toPrev, 2, 0)).forEach(t -> t.check());

		// Percussion
		obj.updateActiveTrackProgram(obj.getActiveTrackIndex(), 66, MMLTrack.NO_CHORUS);
		obj.updateActivePart(true);
		Stream.of(
				new TP1(toNext, 2, 0),
				new TP1(toPrev, 2, 0)).forEach(t -> t.check());

		// Song
		obj.updateActiveTrackProgram(obj.getActiveTrackIndex(), 120, MMLTrack.NO_CHORUS);
		obj.updateActivePart(true);
		Stream.of(
				new TP1(toNext, 2, 3),
				new TP1(toPrev, 2, 3)).forEach(t -> t.check());
	}

	@Test
	public void test_moveTrack1() {
		MMLTrack track1 = new MMLTrack().setMML("MML@c");
		MMLTrack track2 = new MMLTrack().setMML("MML@d");
		MMLTrack track3 = new MMLTrack().setMML("MML@e");
		obj.setMMLselectedTrack(track1);
		obj.addMMLTrack(track2);
		obj.addMMLTrack(track3);

		MabiDLS dls = MabiDLS.getInstance();
		dls.setMute(1, true);

		assertEquals(false, dls.getMute(0));
		assertEquals(true, dls.getMute(1));
		assertEquals(false, dls.getMute(2));

		obj.moveTrack(0); // 2 - 0

		assertSame(track3, obj.getMMLScore().getTrack(0));
		assertSame(track1, obj.getMMLScore().getTrack(1));
		assertSame(track2, obj.getMMLScore().getTrack(2));
		assertEquals(false, dls.getMute(0));
		assertEquals(false, dls.getMute(1));
		assertEquals(true, dls.getMute(2));

		obj.moveTrack(2); // 0 - 2

		assertSame(track1, obj.getMMLScore().getTrack(0));
		assertSame(track2, obj.getMMLScore().getTrack(1));
		assertSame(track3, obj.getMMLScore().getTrack(2));
		assertEquals(false, dls.getMute(0));
		assertEquals(true, dls.getMute(1));
		assertEquals(false, dls.getMute(2));
	}

	@Test
	public void test_changeInst() throws Exception {
		MMLTrack track1 = createMMLTrack(1200, 400, 400, 1200, false);
		MMLScore score = new MMLScore();
		score.addTrack(track1);
		obj.setMMLScore(score);

		JTabbedPane tabbedPane = (JTabbedPane) getField("tabbedPane");
		MMLTrackView view = (MMLTrackView) tabbedPane.getComponentAt(0);

		assertEquals(false, obj.getFileState().canUndo());
		assertEquals(false, obj.getFileState().canRedo());
		assertEquals(false, obj.getSelectedTrack().isExcludeSongPart());
		assertEquals("*Rank 1 ( 1200, 400, 400, 1200 )", view.getRankText());

		// Exclude the song part
		view.getSongComboBox().setSelectedIndex(3);
		assertEquals(true, obj.getSelectedTrack().isExcludeSongPart());
		assertEquals("*Rank 7` ( 1200, 400, 400 )", view.getRankText());

		// Change to a song instrument
		view.getComboBox().setSelectedIndex(39);
		assertEquals(InstType.VOICE, MabiDLS.getInstance().getInstByProgram(obj.getSelectedTrack().getProgram()).getType());
		assertEquals(false, obj.getSelectedTrack().isExcludeSongPart());
		assertEquals("*Rank 1 ( 1200, 400, 400, 1200 )", view.getRankText());

		assertEquals(true, obj.getFileState().canUndo());
		assertEquals(false, obj.getFileState().canRedo());

		// undo
		obj.undo();
		assertEquals(0, obj.getMMLScore().getTrack(0).getProgram());
		assertEquals(-2, obj.getMMLScore().getTrack(0).getSongProgram());
		assertEquals(true, obj.getFileState().canUndo());
		assertEquals(true, obj.getFileState().canRedo());
		assertEquals(true, obj.getSelectedTrack().isExcludeSongPart());
		assertEquals("Rank 7` ( 1200, 400, 400 )", view.getRankText());

		// undo
		obj.undo();
		assertEquals(0, obj.getMMLScore().getTrack(0).getProgram());
		assertEquals(-1, obj.getMMLScore().getTrack(0).getSongProgram());
		assertEquals(false, obj.getFileState().canUndo());
		assertEquals(true, obj.getFileState().canRedo());
		assertEquals(false, obj.getSelectedTrack().isExcludeSongPart());
		assertEquals("Rank 1 ( 1200, 400, 400, 1200 )", view.getRankText());
	}

	@Test
	public void test_changeInst2() throws Exception {
		MabiIccoProperties.getInstance().percussionMotionFix.set(true);
		var m = new MabiIcco(null);
		MMLTrack.setPercussionMotionFixFunction(t -> m.percussionMotionFix(t));

		MMLTrack track1 = createMMLTrack(1200, 400, 400, 1200, false);
		MMLScore score = new MMLScore();
		score.addTrack(track1);
		obj.setMMLScore(score);

		JTabbedPane tabbedPane = (JTabbedPane) getField("tabbedPane");
		MMLTrackView view = (MMLTrackView) tabbedPane.getComponentAt(0);

		assertEquals(false, obj.getFileState().canUndo());
		assertEquals(false, obj.getFileState().canRedo());
		assertEquals(false, obj.getSelectedTrack().isExcludeSongPart());
		assertEquals("*Rank 1 ( 1200, 400, 400, 1200 )", view.getRankText());

		// Change to a percussion instrument (the MML is regenerated for percussion motion correction)
		view.getComboBox().setSelectedIndex(27);
		assertEquals(InstType.PERCUSSION, MabiDLS.getInstance().getInstByProgram(obj.getSelectedTrack().getProgram()).getType());
		assertEquals("Rank 1 ( 1200, 400, 400, 1200 )", view.getRankText());

		MabiIccoProperties.getInstance().percussionMotionFix.set(false);
	}
}
