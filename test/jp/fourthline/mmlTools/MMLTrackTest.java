/*
 * Copyright (C) 2013-2024 たんらる
 */

package jp.fourthline.mmlTools;

import static org.junit.Assert.*;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

import org.junit.After;
import org.junit.Before;
import org.junit.Ignore;
import org.junit.Test;

import jp.fourthline.mmlTools.core.MMLTools;
import jp.fourthline.mmlTools.core.MMLException;
import jp.fourthline.mmlTools.optimizer.MMLStringOptimizer;

/**
 * @author fourthline
 *
 */
public class MMLTrackTest {
	@Before
	public void setup() {
		MMLBuilder.setMMLVZeroTempo(true);
		MMLStringOptimizer.setOptimizeLevel(MMLStringOptimizer.GEN2);
	}

	@After
	public void cleanup() {
		MMLBuilder.setMMLVZeroTempo(true);
		MMLStringOptimizer.setOptimizeLevel(MMLStringOptimizer.GEN2);
	}

	/**
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void testGetMMLStrings() throws MMLExceptionList, MMLVerifyException {
		MMLTrack track = new MMLTrack().setMML("MML@aaa,bbb,ccc,ddd;");
		String[] expect = {
				"a8t150v0a8v8aa", // tempo only in the melody part.
				"bbb",
				"ccc",
				"d8t150v0d8v8dd"
		};
		new MMLTempoEvent(150, 48).appendToListElement(track.getGlobalTempoList());
		String[] mml = track.generate().getMabiMMLArray();

		assertArrayEquals(expect, mml);
	}

	@Test
	public void testGetMMLStringsMusicQ() throws MMLExceptionList, MMLVerifyException {
		MMLTrack track = new MMLTrack().setMML("MML@aaa,bbb,ccc,ddd;");
		String[] expect = {
				"a8t150v0a8v8aa", // tempo only in the melody part.
				"bbb",
				"ccc",
				"d8t150v0d8v8dd"
		};
		new MMLTempoEvent(150, 48).appendToListElement(track.getGlobalTempoList());
		String[] mml = track.generate().getMabiMMLArray();

		assertArrayEquals(expect, mml);
	}


	private void checkPlayTimeAndMabinogiTime(String mml) {
		MMLTrack track = new MMLTrack().setMML(mml);
		MMLTools tools = new MMLTools(mml);
		try {
			tools.parseMMLforMabinogi();
			tools.parsePlayMode(false);
			double expectPlayTime = tools.getPlayTime();
			double expectMabinogiTime = tools.getMabinogiTime();
			System.out.printf("playTime: %f, mabinogiTime: %f\n", expectPlayTime, expectMabinogiTime);

			assertEquals(expectPlayTime, track.getPlayTime(), 0.001);
			assertEquals(expectMabinogiTime, track.getMabinogiTime(), 0.001);
		} catch (MMLException e) {
			e.printStackTrace();
		}
	}

	/**
	 * test aaaa
	 * @throws Exception
	 */
	@Test
	public void testTime_0() throws Exception {
		String mml = "MML@aaaa;";

		checkPlayTimeAndMabinogiTime(mml);
	}

	/**
	 * Tempo change: the type that gets cut off partway
	 */
	@Test
	public void testPlayingShort() throws Exception {
		String mml = "MML@t90cccccccccccct150cccc,eeeeeeeeeeeeeeeedddd,;";

		checkPlayTimeAndMabinogiTime(mml);
	}

	/**
	 * Tempo change: the type that doesn't end
	 */
	@Test
	public void testPlayingLong() throws Exception {
		String mml = "MML@t150cccccccccccct90cccc,eeeeeeeeeeeeeeee,;";

		checkPlayTimeAndMabinogiTime(mml);
	}

	/**
	 * Tempo change: the type that doesn't end
	 */
	@Test
	public void testPlayingLong2() throws Exception {
		String mml = "MML@t150cccccccccccct90c,eeeeeeeeeeeeeeee;";

		checkPlayTimeAndMabinogiTime(mml);
	}

	/**
	 * Tempo change: MML correction for the type that gets cut off partway
	 */
	@Ignore // 2017/01/07: tailFix not needed since the MusicQ update.
	@Test
	public void testPlayingShortMML() throws Exception {
		String mml       = "MML@t90cccccccccccct150cccc,eeeeeeeeeeeeeeeedddd,;";
		String expectMML = "MML@t90cccccccccccct150ccccr1,eeeeeeeeeeeeeeeedddd,;";

		MMLTrack track = new MMLTrack().setMML(mml);
		assertEquals(expectMML, track.generate().getMabiMML());
	}

	/**
	 * Tempo change: MML correction for the type that doesn't end
	 */
	@Ignore // 2017/01/07: tailFix not needed since the MusicQ update.
	@Test
	public void testPlayingLongMML() throws Exception {
		String mml =       "MML@t150cccccccccccct90cccc,eeeeeeeeeeeeeeee,;";
		String expectMML = "MML@t150cccccccccccct90cccct150,eeeeeeeeeeeeeeee,;";

		MMLTrack track = new MMLTrack().setMML(mml);
		assertEquals(expectMML, track.generate().getMabiMML());
	}

	/**
	 * Tempo change: MML correction for the type that doesn't end
	 */
	@Ignore // 2017/01/07: tailFix not needed since the MusicQ update.
	@Test
	public void testPlayingLong2MML() throws Exception {
		String mml =       "MML@t150cccccccccccct90c,eeeeeeeeeeeeeeee;";
		String expectMML = "MML@t150cccccccccccct90cr2.v0c64t150,eeeeeeeeeeeeeeee,;";

		MMLTrack track = new MMLTrack().setMML(mml);
		assertEquals(expectMML, track.generate().getMabiMML());
	}

	/**
	 * Split tick across a tempo change is undefined (minimum-tick approximation) = Exception
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Ignore // 2017/01/07: tailFix not needed since the MusicQ update.
	@Test
	public void testGeneric00() throws MMLExceptionList, MMLVerifyException {
		String mml =       "MML@ggt150gg,rr8r16.a24aa;";
		String expectMML = "MML@ggt150ggr64,rr8r16.a32&a64aa,;";

		MMLTrack track = new MMLTrack().setMML(mml);
		assertEquals(expectMML, track.generate().getMabiMML());
	}

	/**
	 * Multiple following tempo commands when the melody is short
	 */
	@Test
	public void testTempo_all0() throws Exception {
		String mml =        "MML@,t150c1c1t120c1c1t130c1c1;";
		String expectMML1 = "MML@t150l1rrt120rrt130,l1cccccc,;";
		String expectMML2 = "MML@t150l1rv0dt120rdt130,l1cccccc,;";

		MMLTrack track = new MMLTrack().setMML(mml);
		track.setOptTempoOnlyMelody(true);
		assertEquals(expectMML1, track.generate().getOriginalMML());
		assertEquals(expectMML2, track.generate().getMabiMML());
	}

	/**
	 * tempo tail
	 * Notes that overlap the v0c correction may not sound. (mabi)
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void testTempo_tail0() throws MMLExceptionList, MMLVerifyException {
		String mml =        "MML@,c2t130&c1.t200r1t180";
		String expectMML1 = "MML@r2t130l1r.t200rt180,l1c&c,;";
		String expectMML2 = "MML@v0d2t130,l1c&c,;";

		MMLTrack track = new MMLTrack().setMML(mml);
		assertEquals(expectMML1, track.generate().getOriginalMML());
		assertEquals(expectMML2, track.generate().getMabiMML());
	}

	@Test
	public void testEquals_0() {
		MMLTrack track1 = new MMLTrack().setMML("MML@aaa");
		MMLTrack track2 = new MMLTrack().setMML("MML@a8.&a16aa");
		MMLTrack track3 = new MMLTrack().setMML("MML@aab");
		MMLTrack track4 = new MMLTrack().setMML("MML@at150aa");
		MMLTrack track5 = new MMLTrack().setMML("MML@aav10a");
		MMLTrack track6 = new MMLTrack().setMML("MML@aaa.");
		MMLTrack track7 = new MMLTrack().setMML("MML@t120aaa");
		MMLTrack track8 = new MMLTrack().setMML("MML@l16a&a&a&al4aa");
		MMLTrack track9 = new MMLTrack().setMML("MML@l16a&a&a&al4aa");

		assertTrue( track1.equals(track2) );
		assertFalse( track1.equals(track3) );
		assertFalse( track1.equals(track4) );
		assertFalse( track1.equals(track5) );
		assertFalse( track1.equals(track6) );
		assertFalse( track1.equals(track7) );
		assertFalse( track1.equals(track8) );
		assertTrue( track8.equals(track9) );
		assertFalse( track1.equals("") );
	}

	@Test
	public void test_generate0() {
		MMLTrack track = new MMLTrack();
		System.out.println(track.mmlRankFormat());
		assertEquals('R', track.mmlRankFormat().charAt(0)); // generated mml
	}

	@Test
	public void test_generate1() {
		MMLTrack track = new MMLTrack().setMML("MML@a4a4a4a4");
		System.out.println(track.mmlRankFormat());
		assertEquals('*', track.mmlRankFormat().charAt(0)); // not generated mml
	}

	/**
	 * Unnecessary trailing tempo (time calculation).
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void test_generateTailTempo0() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t120ddddddddrrrrt60,cccccccc";
		String expect = "MML@t120dddddddd,cccccccc,;";
		MMLTrack track = new MMLTrack().setMML(input);
		track.generate();
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_empty() {
		MMLTrack track = new MMLTrack();
		assertTrue( track.isEmpty() );

		track.setMML("MML@aaa;");
		assertFalse( track.isEmpty() );
	}

	@Test
	public void test_setPanpot() {
		MMLTrack track = new MMLTrack();
		assertEquals(64, track.getPanpot());

		track.setPanpot(-1);
		assertEquals(0, track.getPanpot());

		track.setPanpot(128);
		assertEquals(127, track.getPanpot());
	}

	@Test
	public void test_invalidMML() {
		MMLTrack track = new MMLTrack();
		assertEquals("MML@,,;", track.getOriginalMML());
		assertEquals("MML@,,;", track.getMabiMML());
		track.setMML("aaa");
		assertEquals("MML@,,;", track.getOriginalMML());
		assertEquals("MML@,,;", track.getMabiMML());
	}

	@Test
	public void test_parseGameFormat() {
		String mml = "タイトル : mml1\n作曲者 : author\nメロディー : AAA\n和音 1 : BBB\n和音 2 : CCC\n歌 : DDD\n";
		String expect = "MML@AAA,BBB,CCC,DDD;";
		MMLTrack track = new MMLTrack().setMML(mml);
		assertEquals(expect, track.getOriginalMML());
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_parseGameFormat_invalid() {
		String mml = "タイトル : mml1\n作曲者 : author\nメロディー : AAA\n和音 1 : BBB\n和音 2 : CCC\nDDD\n";
		String expect = "MML@,,;";
		MMLTrack track = new MMLTrack().setMML(mml);
		assertEquals(expect, track.getOriginalMML());
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_musicq_tempo_00() throws MMLExceptionList, MMLVerifyException {
		String mml = "MML@a&a&a,rrt120,c";
		String expect = "MML@a2.,v0d2t120,c;";
		MMLTrack track = new MMLTrack().setMML(mml).generate();
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_musicq_tempo_01() throws MMLExceptionList, MMLVerifyException {
		String mml = "MML@a&a&a,rrt120,rc";
		String expect = "MML@a2.,,rct120;";
		MMLTrack track = new MMLTrack().setMML(mml).generate();
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_musicq_tempo_02() throws MMLExceptionList, MMLVerifyException {
		String mml = "MML@a&a&a,rrt120,rrc";
		String expect = "MML@a2.,,v0c2t120v8c;";
		MMLTrack track = new MMLTrack().setMML(mml).generate();
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_musicq_tempo_03() throws MMLExceptionList, MMLVerifyException {
		String mml = "MML@a&a&a,rrt120,rc&c";
		String expect = "MML@a2.,v0d2t120,rc2;";
		MMLTrack track = new MMLTrack().setMML(mml).generate();
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_musicq_tempo_04() throws MMLExceptionList, MMLVerifyException {
		String mml = "MML@a2,l1c&c&c&c,l1<a&a;";
		String expect = "MML@l2av0dt121l1rdt123,l1c.&c.&c,l1<a&at122;";
		MMLTrack track = new MMLTrack().setMML(mml);
		track.getGlobalTempoList().add(new MMLTempoEvent(121, 96*4));
		track.getGlobalTempoList().add(new MMLTempoEvent(122, 96*8));
		track.getGlobalTempoList().add(new MMLTempoEvent(123, 96*12));
		track.generate();
		assertEquals(expect, track.getMabiMML());
	}

	/**
	 * When outputting tempo to a harmony part, keep it from overlapping notes in the other parts
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException 
	 */
	@Test
	public void test_musicq_tempo_05() throws MMLExceptionList, MMLVerifyException {
		String mml = "MML@c1&c1,rrt230,;";
		String expect = "MML@l1c&c,v0d2t230,;";
		MMLTrack track = new MMLTrack().setMML(mml);
		track.generate();
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_musicq_tempo_06() throws MMLExceptionList, MMLVerifyException {
		MMLBuilder.setMMLVZeroTempo(false);

		String mml = "MML@c48,r64t230,;";
		String expect = "MML@c48,r64t230,;";
		MMLTrack track = new MMLTrack().setMML(mml);
		track.generate();
		assertEquals(expect, track.getMabiMML());
	}

	/**
	 * Tempo within a rest (too few ticks), tempo output to the harmony
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void test_musicq_tempo_07() throws MMLExceptionList, MMLVerifyException {
		MMLBuilder.setMMLVZeroTempo(false);

		String mml = "MML@r5r18<f+,rt240,;";
		String expect = "MML@r5r18<f+,rt240,;";
		MMLTrack track = new MMLTrack().setMML(mml);
		track.generate();
		assertEquals(expect, track.getMabiMML());
	}

	/**
	 * Tempo within a rest (too few ticks), tempo output to the harmony
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void test_musicq_tempo_08() throws MMLExceptionList, MMLVerifyException {
		MMLBuilder.setMMLVZeroTempo(false);

		String mml = "MML@<g+5&g+20r5r18g+,rt240,;";
		String expect = "MML@<g+5&g+20r5r18g+,rt240,;";
		MMLTrack track = new MMLTrack().setMML(mml);
		track.generate();
		assertEquals(expect, track.getMabiMML());
	}

	/**
	 * Tempo within a rest (too few ticks), harmony output not allowed, no tempo within TickLength (exception expected)
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test(expected = MMLExceptionList.class)
	public void test_musicq_tempo_09() throws MMLExceptionList, MMLVerifyException {
		MMLBuilder.setMMLVZeroTempo(false);

		String mml = "MML@r5r18c,r5r18d,r5r18e;";
		MMLTrack track = new MMLTrack().setMML(mml);
		track.getGlobalTempoList().add(new MMLTempoEvent(140, 96));
		track.generate();
	}

	/**
	 * Tempo within a rest (too few ticks), harmony output not allowed, no tempo within TickLength
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void test_musicq_tempo_10() throws MMLExceptionList, MMLVerifyException {
		MMLBuilder.setMMLVZeroTempo(false);

		String mml = "MML@r5r18c,r5r18d,r5r18e;";
		String expect = "MML@r5r18c,r5r18d,r5r18e;";
		MMLTrack track = new MMLTrack().setMML(mml);
		track.getGlobalTempoList().add(new MMLTempoEvent(140, 96*4));
		track.generate();
		assertEquals(expect, track.getMabiMML());
	}

	@Test
	public void test_clone() throws MMLExceptionList, MMLVerifyException {
		MMLTrack t1 = new MMLTrack().setMML("MML@aaat130,b8c6,rc,rrd;");
		List<MMLEventList> importedList = new ArrayList<>();
		t1.setPanpot(1);
		t1.setProgram(2);
		t1.setProgram(-2);
		t1.setDisableNopt(true);

		MMLTrack t2 = t1.clone();

		assertEquals("MML@aaat130,b8c6,rc,rrd;", t2.getMabiMML());
		assertEquals("MML@aaat130,b8c6,rc,rrd;", t2.getOriginalMML());
		assertEquals(t1.getPanpot(), t2.getPanpot());
		assertEquals(t1.getProgram(), t2.getProgram());
		assertEquals(t1.getSongProgram(), t2.getSongProgram());
		assertEquals(null, t1.getImportedData());

		t1.getMMLEventList().get(0).getMMLNoteEventList().get(0).setNote(99);
		t1.generate();
		t1.setImportedData(MMLScoreSerializer.toStringImportedData(importedList));

		assertEquals("MML@o8d+o4aa,b8c6,rc,r2d;", t1.getMabiMML());
		assertEquals("MML@aaat130,b8c6,rc,rrd;", t2.getMabiMML());
		assertEquals("MML@aaat130,b8c6,rc,rrd;", t2.getOriginalMML());

		MMLTrack t3 = t1.clone();

		assertEquals("MML@o8d+o4aa,b8c6,rc,r2d;", t3.getMabiMML());
		assertEquals("MML@o8d+o4aat130,b8c6,rc,r2dt130;", t3.getOriginalMML());
		assertEquals(true, t3.getDisableNopt());
		assertEquals(importedList, MMLScoreSerializer.parseImportedData(t3.getImportedData()));
	}

	@Test
	public void test_startOffset_01() {
		var track = new MMLTrack(0, 0, 0).setMML("MML@a,b,c,d;");

		Arrays.asList(0, 1, 2, 3).forEach(t -> 
		assertEquals(0, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));

		// Check that setting the start offset moves all the notes
		track.setStartOffset(96, null);
		Arrays.asList(0, 1, 2, 3).forEach(t -> 
		assertEquals(96, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));
	}

	@Test
	public void test_startOffset_02() {
		var track = new MMLTrack(96, 0, 0).setMML("MML@a,b,c,d;");

		// Check when the start offset is set from the beginning
		Arrays.asList(0, 1, 2, 3).forEach(t -> 
		assertEquals(96, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));

		// Notes don't move for an individual start position
		track.setStartDelta(-48);
		track.setStartSongDelta(-48);
		Arrays.asList(0, 1, 2).forEach(t -> 
		assertEquals(96, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));
		Arrays.asList(3).forEach(t -> 
		assertEquals(96, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));

		// Set again
		track.setStartDelta(-96);
		track.setStartSongDelta(-96);
		Arrays.asList(0, 1, 2).forEach(t -> 
		assertEquals(96, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));
		Arrays.asList(3).forEach(t -> 
		assertEquals(96, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));
	}

	@Test
	public void test_startOffset_04() {
		var track = new MMLTrack(96, 0, 0).setMML("MML@ra,rb,rc,rd;");

		// Check when the start offset is set from the beginning
		Arrays.asList(0, 1, 2, 3).forEach(t -> 
		assertEquals(192, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));

		// Notes don't move for an individual start position
		track.setStartDelta(48);
		track.setStartSongDelta(48);
		Arrays.asList(0, 1, 2).forEach(t -> 
		assertEquals(192, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));
		Arrays.asList(3).forEach(t -> 
		assertEquals(192, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));

		// Set again
		track.setStartDelta(96);
		track.setStartSongDelta(96);
		Arrays.asList(0, 1, 2).forEach(t -> 
		assertEquals(192, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));
		Arrays.asList(3).forEach(t -> 
		assertEquals(192, track.getMMLEventAtIndex(t).getMMLNoteEventList().get(0).getTickOffset()));
	}

	@Test(expected = IllegalArgumentException.class)
	public void test_startOffset_03() {
		var track = new MMLTrack(96, 0, 0).setMML("MML@a,b,c,d;");

		// A negative offset is not applied.
		track.setStartDelta(-97);
	}

	@Test
	public void test_startOffset_mml() throws MMLExceptionList, MMLVerifyException {
		var track = new MMLTrack(384, 0, -96).setMML("MML@a,b,c,d;");
		track.getGlobalTempoList().add(new MMLTempoEvent(180, 0));
		track.getGlobalTempoList().add(new MMLTempoEvent(140, 96));
		track.getGlobalTempoList().add(new MMLTempoEvent(110, 192));
		track.getGlobalTempoList().add(new MMLTempoEvent(100, 384));
		track.generate();

		assertEquals("MML@t100a,b,c,t110d;", track.getMabiMML());
	}

	@Test
	public void test_startOffset_mml2() throws MMLExceptionList, MMLVerifyException {
		var track = new MMLTrack(384, 0, -96).setMML("MML@a,b,c,d;");
		track.getGlobalTempoList().add(new MMLTempoEvent(180, 0));
		track.getGlobalTempoList().add(new MMLTempoEvent(140, 96));
		track.getGlobalTempoList().add(new MMLTempoEvent(110, 192));
		track.getGlobalTempoList().add(new MMLTempoEvent(100, 384));
		track.generate();

		assertEquals("MML@t100a,b,c,t110d;", track.getMabiMML());
	}

	/**
	 * Attack delay correction test
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void test_attackDelayCorrect_1() throws MMLExceptionList, MMLVerifyException {
		var track = new MMLTrack(0, 0, 0).setMML("MML@aa,bb,cc,dd;");
		track.setAttackDelayCorrect(-6);
		track.setAttackSongDelayCorrect(-12);

		track.generate();
		assertEquals("MML@aa,bb,cc,dd;", track.getOriginalMML());
		assertEquals("MML@a8&a9a,b8&b9b,c8&c9c,d8&d16.d;", track.getMabiMML());

		track.generate();
		assertEquals("MML@aa,bb,cc,dd;", track.getOriginalMML());
		assertEquals("MML@a8&a9a,b8&b9b,c8&c9c,d8&d16.d;", track.getMabiMML());
	}

	/**
	 * Attack delay correction test
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void test_attackDelayCorrect_2() throws MMLExceptionList, MMLVerifyException {
		var track = new MMLTrack(0, 384, 0).setMML("MML@a1,,,b1;");
		track.getGlobalTempoList().add(new MMLTempoEvent(60, 0));
		track.getGlobalTempoList().add(new MMLTempoEvent(240, 384));

		track.setAttackDelayCorrect(-6);
		track.setAttackSongDelayCorrect(-12);
		track.generate();
		assertEquals("MML@t240a1,,,t60b1t240;", track.getOriginalMML());
		assertEquals("MML@t240a2&a.&a9,,,t60b2&b.&b16.;", track.getMabiMML());
		track.generate();
		assertEquals("MML@t240a1,,,t60b1t240;", track.getOriginalMML());
		assertEquals("MML@t240a2&a.&a9,,,t60b2&b.&b16.;", track.getMabiMML());
		track.setOptTempoOnlyMelody(true);

		track.setAttackDelayCorrect(6);
		track.setAttackSongDelayCorrect(12);
		track.generate();
		assertEquals("MML@t240a1,,,t60b1t240;", track.getOriginalMML());
		assertEquals("MML@t60v0c64t240v8a1,,,v0c32t60v8b1;", track.getMabiMML());
		track.setOptTempoOnlyMelody(false);
		track.generate();
		assertEquals("MML@t240a1,,,t60b1t240;", track.getOriginalMML());
		assertEquals("MML@t60v0c64t240v8a1,,,v0c32t60v8b1;", track.getMabiMML());
	}

	/**
	 * 64-bit mabi ensemble gap correction
	 * @throws MMLExceptionList
	 * @throws MMLVerifyException
	 */
	@Test
	public void test_64bitMabi_01() throws MMLExceptionList, MMLVerifyException {
		var track = new MMLTrack();
		track.setFix64(true);
		track.setMML("MML@a1a1a1");
		assertEquals("MML@l1aaa,,;", track.generate().getMabiMML());

		track.getGlobalTempoList().add(new MMLTempoEvent(130, 0));
		assertEquals("MML@t130l1aaa,,;", track.generate().getMabiMML());

		track.getGlobalTempoList().add(new MMLTempoEvent(60, 384));
		track.getGlobalTempoList().add(new MMLTempoEvent(240, 3840));
		assertEquals("MML@t130l1at60aat130,,;", track.generate().getMabiMML());

		track.getGlobalTempoList().remove(0);
		assertEquals("MML@l1at60aat120,,;", track.generate().getMabiMML());

		// The tempo at the start and at the end is the same
		track.setMML("MML@a1");
		assertEquals("MML@a1,,;", track.generate().getMabiMML());

		// Song part
		track.setMML("MML@,,,a1");
		assertEquals("MML@,,,a1;", track.generate().getMabiMML());

		// Output to the harmony parts
		track.setMML("MML@a1a1a1,,r1r1r1r1c1,a1a1a1a1;");
		assertEquals("MML@l1at60aa,,l1r.r.rct120,l1at60aaat120;", track.generate().getMabiMML());

		// Song part
		track.setMML("MML@,,,a1");
		assertEquals("MML@,,,a1;", track.generate().getMabiMML());
	}

	@Test
	public void test_64bitMabi_02() throws MMLExceptionList, MMLVerifyException {
		var track = new MMLTrack();
		track.setFix64(true);
		MMLBuilder.setMMLVZeroTempo(false);

		track.getGlobalTempoList().add(new MMLTempoEvent(130, 0));
		track.getGlobalTempoList().add(new MMLTempoEvent(60, 384));
		track.getGlobalTempoList().add(new MMLTempoEvent(240, 3840));

		// Pattern with tempo output to the harmonies enabled
		track.setMML("MML@,c2,,a1");
		assertEquals("MML@,t130c2,,t130a1;", track.generate().getMabiMML());
		track.setMML("MML@,c1c1,,a1a1");
		assertEquals("MML@,t130l1ct60ct130,,t130l1at60at130;", track.generate().getMabiMML());

		// Pattern with tempo output to the harmonies disabled (the tempo for gap correction is still allowed in the harmony parts)
		track.setOptTempoOnlyMelody(true);
		assertEquals("MML@t130r1t60,l1cct130,,t130l1at60at130;", track.generate().getMabiMML());
		track.setMML("MML@,c2,b2.,a1");
		assertEquals("MML@t130,c2,b2.,t130a1;", track.generate().getMabiMML());
	}

	@Test
	public void test_disableNopt() throws MMLExceptionList, MMLVerifyException {
		String mml1 = "MML@o7ccco0d+o7cccc,,;";
		String mml2 = "MML@o7cccn3cccc,,;";
		var track = new MMLTrack().setMML("MML@o7ccco0d+o7cccc");

		// Old algorithm, N enabled
		MMLStringOptimizer.setOptimizeLevel(MMLStringOptimizer.GEN1);
		track.setDisableNopt(false);
		track.generate();
		assertEquals(mml2, track.getMabiMML());

		// Old algorithm, N disabled
		track.setDisableNopt(true);
		track.generate();
		assertEquals(mml1, track.getMabiMML());

		// MusicQ
		track.generate();
		assertEquals(mml1, track.getMabiMML());

		// New algorithm, N disabled
		MMLStringOptimizer.setOptimizeLevel(MMLStringOptimizer.GEN2);
		track.generate();
		assertEquals(mml1, track.getMabiMML());

		// The N command is enabled for internal data
		assertEquals(mml2, track.getOriginalMML());

		// New algorithm, N enabled
		track.setDisableNopt(false);
		track.generate();
		assertEquals(mml2, track.getMabiMML());
	}

	private void testPercussionMotionFix(String input, String expect) throws MMLExceptionList, MMLVerifyException {
		MMLTrack.setPercussionMotionFixFunction(t -> true);
		MMLTrack track = new MMLTrack().setMML(input);

		track.generate();
		assertEquals(expect, track.getMabiMML());

		MMLTrack.setPercussionMotionFixFunction(t -> false);
	}

	@Test
	public void testPercussionMotionFix_1() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t120l1.rrrrrrrrrrrrrrr1r3r29g64rrrrrrrrrrrrrrr1r3r29g64,,;";
		String expect = "MML@t120l1.rrrrrrrrrrrrrrr1r3r29g64rrrrrrrrrrrrrrr1r3r29g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_2() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t120l1.rrrrrrrrrrrrrrr1r3r27g64rrrrrrrrrrrrrrr1r3r27g64,,;";
		String expect = "MML@t120l1.rrrrrrrrrrrrrrr1r3v0c27v8g64rrrrrrrrrrrrrrr1r3v0c27v8g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_3() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t121l1.rrrrrrrrrrrrrrrr18g64rrrrrrrrrrrrrrrr18g64,,;";
		String expect = "MML@t121l1.rrrrrrrrrrrrrrrr18g64rrrrrrrrrrrrrrrr18g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_4() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t121l1.rrrrrrrrrrrrrrrr17g64rrrrrrrrrrrrrrrr17g64,,;";
		String expect = "MML@t121l1.rrrrrrrrrrrrrrrv0c17v8g64rrrrrrrrrrrrrrrv0c17v8g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_5() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t255l1.rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1r29g64rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1r29g64,,;";
		String expect = "MML@t255l1.rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1r29g64rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1r29g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_6() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t255l1.rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1r27g64rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1r27g64,,;";
		String expect = "MML@t255l1.rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1v0c27v8g64rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr1v0c27v8g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_7() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t32l1.rrrr1r5.r6g64rrrr1r5.r6g64,,;";
		String expect = "MML@t32l1.rrrr1r5.r6g64rrrr1r5.r6g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_8() throws MMLExceptionList, MMLVerifyException {
		String input  = "MML@t32l1.rrrr1r3r11.g64rrrr1r3r11.g64,,;";
		String expect = "MML@t32l1.rrrr1r3v0c11.v8g64rrrr1r3v0c11.v8g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_8t() throws MMLExceptionList, MMLVerifyException {
		MMLBuilder.setMMLVZeroTempo(false);
		String input  = "MML@r2t32l1.rrrr1r3r11.g64rrrr1r3r11.g64,,;";
		String expect = "MML@v0c2t32l1.rrrr1r3c11.v8g64rrrr1r3v0c11.v8g64,,;";
		testPercussionMotionFix(input, expect);
	}

	/**
	 * If already replaced because of the length, no replacement is needed before the tempo.
	 */
	@Test
	public void testPercussionMotionFix_8t2() throws MMLExceptionList, MMLVerifyException {
		MMLBuilder.setMMLVZeroTempo(false);
		String input  = "MML@r2t32l1.rrrr1r3r11.g64rrrr1r3r11.t150g64,,;";
		String expect = "MML@v0c2t32l1.rrrr1r3c11.v8g64rrrr1r3v0c11.t150v8g64,,;";
		testPercussionMotionFix(input, expect);
	}

	@Test
	public void testPercussionMotionFix_parts() throws MMLExceptionList, MMLVerifyException {
		// Applies to the melody part only
		MMLBuilder.setMMLVZeroTempo(false);
		String input  = "MML@r1r1t55r1r1g8g8g8g8l1.rrrrrrrrl8dddd,r1r1t55r1r1g8g8g8g8l1.rrrrrrrrl8dddd,r1r1t55r1r1g8g8g8g8l1.rrrrrrrrl8dddd,r1r1t55r1r1g8g8g8g8l1.rrrrrrrrl8dddd;";
		String expect = "MML@l1rv0ct55rrv8l8ggggl1.rrrrrrv0crv8l8dddd,l1.rrr1g8g8g8g8rrrrrrrrl8dddd,l1.rrr1g8g8g8g8rrrrrrrrl8dddd,l1rrt55rrl8ggggl1.rrrrrrrrl8dddd;";
		testPercussionMotionFix(input, expect);
	}
}
