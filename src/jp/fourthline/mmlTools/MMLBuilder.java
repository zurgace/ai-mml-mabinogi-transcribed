/*
 * Copyright (C) 2022-2025 たんらる
 */

package jp.fourthline.mmlTools;

import java.util.ArrayList;
import java.util.LinkedList;
import java.util.List;

import jp.fourthline.mmlTools.core.MMLTicks;
import jp.fourthline.mmlTools.logger.MMLLogger;
import jp.fourthline.mmlTools.core.MMLException;
import jp.fourthline.mmlTools.core.MMLRestTicks;

public final class MMLBuilder {
	private static final int STRING_BUILDER_SIZE = 2048;

	/** VZero Tempo: converts "rest + tempo" -> "V0 note + tempo". A correction for Mabinogi before the 64-bit client. */
	private static boolean globalVZeroTempo = true;
	public static void setMMLVZeroTempo(boolean b) {
		globalVZeroTempo = b;
	}

	private final MMLEventList eventList;
	private final int startOffset;
	private final int initOct;

	private final List<MMLExceptionList.Entry> errList = new ArrayList<>();

	public static final int INIT_OCT = 4;

	private final boolean percussionMotionFix;
	private int currentTempo = MMLTempoEvent.INITIAL_TEMPO;

	private boolean tempoVZeroCombine = true;

	private MMLLogger logger;
	public MMLBuilder setLogger(MMLLogger logger) {
		this.logger = logger;
		return this;
	}

	public static MMLBuilder create(MMLEventList eventList) {
		return new MMLBuilder(eventList, 0, INIT_OCT, false);
	}

	public static MMLBuilder create(MMLEventList eventList, int startOffset) {
		return new MMLBuilder(eventList, startOffset, INIT_OCT, false);
	}

	public static MMLBuilder create(MMLEventList eventList, int startOffset, boolean percussionMotionFix) {
		return new MMLBuilder(eventList, startOffset, INIT_OCT, percussionMotionFix);
	}

	public static MMLBuilder create(MMLEventList eventList, int startOffset, int initOct) {
		return new MMLBuilder(eventList, startOffset, initOct, false);
	}

	public static MMLBuilder create(MMLEventList eventList, int startOffset, int initOct, boolean percussionMotionFix) {
		return new MMLBuilder(eventList, startOffset, initOct, percussionMotionFix);
	}

	private MMLBuilder(MMLEventList eventList, int startOffset, int initOct, boolean percussionMotionFix) {
		this.eventList = eventList;
		this.startOffset = startOffset;
		this.initOct = initOct;
		this.percussionMotionFix = percussionMotionFix;
	}

	/**
	 * Determines the character to use for tempo correction.
	 * @param relationPart     information on the related parts
	 * @param noteEvent        note event at the tick being checked
	 * @param currentOctave    current octave
	 * @return                 character to use for tempo correction
	 * @throws MMLException
	 */
	private char makeTempoChar(List<MMLEventList> relationPart, MMLNoteEvent noteEvent, int currentOctave) throws MMLException {
		boolean[] f = { true, true, true, true, true, true, true };
		// Use the offset positions of the related parts to decide which of abcdefg to use.
		if (relationPart != null) {
			for (var offset : List.of(noteEvent.getTickOffset(), noteEvent.getEndTick())) {
				for (MMLEventList t : relationPart) {
					MMLNoteEvent e = t.searchOnTickOffset(offset);
					if (e != null) {
						if (e.getOctave() == currentOctave) {
							char c = e.toMMLString().toLowerCase().charAt(0);
							int index = c - 'a';
							f[index] = false;
						}
					}
				}
			}
		}

		for (int i = 0; i < f.length; i++) {
			int index = (i + 2) % f.length;
			if (f[index]) {
				return (char)('a' + index);
			}
		}

		return 'c';
	}

	/**
	 * Creates the rest MML from the previous note
	 * @param sb
	 * @param prevNoteEvent
	 * @param currentTempo
	 * @param noteEvent
	 * @throws MMLException
	 */
	private MMLRestTicks insertRestNoteEvent(StringBuilder sb, MMLNoteEvent prevNoteEvent, MMLEvent mmlEvent) throws MMLException {
		int noteSpaceTick = mmlEvent.getTickOffset() - prevNoteEvent.getEndTick();
		var noteEvent = prevNoteEvent.clone();
		MMLRestTicks restTick = new MMLRestTicks(noteSpaceTick, noteEvent);
		if (noteSpaceTick > 0) {
			sb.append( percussionMotionFix ? restTick.toMMLTextWithMotionFix(currentTempo) : restTick.toMMLText() );
			noteEvent.setTick( prevNoteEvent.getTick() + noteSpaceTick );
		}
		return restTick;
	}

	private void logNoteOverTempoBoundary(MMLTempoEvent tempoEvent) {
		if (logger != null) {
			logger.noteOverTempoBoundary(eventList, tempoEvent);
		}
	}

	private MMLNoteEvent insertTempoMML(StringBuilder sb, final MMLNoteEvent prevNoteEvent, MMLTempoEvent tempoEvent, boolean mabiTempo, List<MMLEventList> relationPart) {
		MMLNoteEvent nextPrevNoteEvent = prevNoteEvent.clone();
		if (prevNoteEvent.getEndTick() < tempoEvent.getTickOffset()) {
			int currentOctave = prevNoteEvent.getOctave();
			MMLRestTicks rest = null;
			try {
				rest = insertRestNoteEvent(sb, prevNoteEvent, tempoEvent);
				nextPrevNoteEvent = rest.getPrevNoteEvent();
			} catch (MMLException e) {
				errList.add(new MMLExceptionList.Entry(eventList, prevNoteEvent, e));
			}
			if (mabiTempo && (globalVZeroTempo || percussionMotionFix)) {
				// Replace only the last 'r' with the correction character.
				// No replacement needed if a rest was already inserted just before because of the rest length.
				if ( (rest != null) && (!rest.isLastReplaced()) ) {
					int lastIndex = sb.lastIndexOf("r");
					sb.replace(lastIndex, lastIndex+1, "c");
					var noteEvent = new MMLEventList(sb.toString()).getLastNote();
					try {
						char inChar = makeTempoChar(relationPart, noteEvent, currentOctave);
						sb.replace(lastIndex, lastIndex+1, (prevNoteEvent.getVelocity() != 0) ? "v0"+inChar : ""+inChar);
					} catch (MMLException e) {
						errList.add(new MMLExceptionList.Entry(eventList, noteEvent, e));
					}
					nextPrevNoteEvent.setVelocity(0);
				}
			}
		}
		sb.append(tempoEvent.toMMLString());

		return nextPrevNoteEvent;
	}

	private void insertNoteWithTempo(StringBuilder sb, LinkedList<MMLTempoEvent> localTempoList,
			MMLNoteEvent prevNoteEvent, MMLNoteEvent noteEvent,
			boolean withTempo, boolean mabiTempo) throws MMLExceptionList {
		MMLNoteEvent divNoteEvent = noteEvent.clone();

		// If endTickOffset crosses a tempo change, join with '&'. (withTempo only)
		while ( withTempo && (!localTempoList.isEmpty()) &&
				(divNoteEvent.getTickOffset() < localTempoList.getFirst().getTickOffset()) &&
				(localTempoList.getFirst().getTickOffset() < divNoteEvent.getEndTick()) ) {
			int tick = localTempoList.getFirst().getTickOffset() - divNoteEvent.getTickOffset();

			MMLNoteEvent partNoteEvent = new MMLNoteEvent(divNoteEvent.getNote(), tick, divNoteEvent.getTickOffset(), divNoteEvent.getVelocity());
			try {
				prevNoteEvent = insertRestNoteEvent(sb, prevNoteEvent, partNoteEvent).getPrevNoteEvent();
				sb.append( partNoteEvent.toMMLString(prevNoteEvent) );
			} catch (MMLException e) {
				errList.add(new MMLExceptionList.Entry(eventList, prevNoteEvent, e));
			}

			var tempoEvent = localTempoList.getFirst();
			if (withTempo) {
				logNoteOverTempoBoundary(tempoEvent);
				sb.append( tempoEvent.toMMLString() );
			}
			currentTempo = tempoEvent.getTempo();
			localTempoList.removeFirst();

			divNoteEvent.setTick(divNoteEvent.getTick() - tick);
			divNoteEvent.setTickOffset(divNoteEvent.getTickOffset() + tick);
			prevNoteEvent = partNoteEvent;
			if (withTempo && mabiTempo) {
				divNoteEvent.setVelocity(0);
			} else if (divNoteEvent.getTick() > 0) {
				sb.append('&');
			}
		}

		if (divNoteEvent.getTick() > 0) {
			try {
				prevNoteEvent = insertRestNoteEvent(sb, prevNoteEvent, divNoteEvent).getPrevNoteEvent();
				sb.append( divNoteEvent.toMMLString(prevNoteEvent) );
			} catch (MMLException e) {
				errList.add(new MMLExceptionList.Entry(eventList, divNoteEvent, e));
			}
		}
		if (noteEvent.getVelocity() != divNoteEvent.getVelocity()) {
			sb.append("v").append(noteEvent.getVelocity());
		}
	}

	public String toMMLString() throws MMLExceptionList {
		return toMMLString(false, true);
	}

	public String toMMLString(boolean withTempo, boolean mabiTempo) throws MMLExceptionList {
		return toMMLString(withTempo, mabiTempo, null);
	}

	private LinkedList<MMLTempoEvent> makeLocalTempoList(long totalTick) {
		// The starting point used changes with the tempo and startOffset
		LinkedList<MMLTempoEvent> localTempoList = new LinkedList<>(eventList.getGlobalTempoList());
		while (localTempoList.size() > 1) {
			if (localTempoList.get(1).getTickOffset() <= startOffset) {
				currentTempo = localTempoList.getFirst().getTempo();
				localTempoList.removeFirst();
			} else {
				break;
			}
		}

		return localTempoList;
	}

	/**
	 * Creates the MML string, specifying whether to output tempo.
	 * TODO: this is long...
	 * @param withTempo    if true, returns MML that includes tempo commands.
	 * @param mabiTempo    MML for mabi
	 * @param relationPart information on the related parts referenced during tempo correction
	 * @return
	 * @throws MMLExceptionList
	 */
	public String toMMLString(boolean withTempo, boolean mabiTempo, List<MMLEventList> relationPart) throws MMLExceptionList {
		long totalTick = totalTickRelationPart(relationPart);
		LinkedList<MMLTempoEvent> localTempoList = makeLocalTempoList(totalTick);
		StringBuilder sb = new StringBuilder(STRING_BUILDER_SIZE);

		// initial note: octave 4, tick 0, offset 0, velocity 8
		MMLNoteEvent prevNoteEvent = new MMLNoteEvent(12*initOct, 0, startOffset, MMLNoteEvent.INIT_VOL);
		for (MMLNoteEvent noteEvent : eventList.getMMLNoteEventList()) {
			// Decide whether to insert tempo MML
			while ( (!localTempoList.isEmpty()) && (localTempoList.getFirst().getTickOffset() <= noteEvent.getTickOffset()) ) {
				if (withTempo) {
					// Insert tempo (handles rrrT***N)
					prevNoteEvent = insertTempoMML(sb, prevNoteEvent, localTempoList.getFirst(), mabiTempo, relationPart);
				}
				currentTempo = localTempoList.getFirst().getTempo();
				localTempoList.removeFirst();
			}

			insertNoteWithTempo(sb, localTempoList, prevNoteEvent, noteEvent, withTempo, mabiTempo);
			prevNoteEvent = noteEvent;
		}

		// If tempos remain, append them.
		while (!localTempoList.isEmpty()) {
			MMLTempoEvent tempo = localTempoList.getFirst();
			if (mabiTempo && (tempo.getTickOffset() >= totalTick)) {
				// For mabi-MML, don't add an unnecessary trailing tempo.
				break;
			}
			if (withTempo) {
				// Insert tempo (handles rrrT***N)
				prevNoteEvent = insertTempoMML(sb, prevNoteEvent, tempo, mabiTempo, relationPart);
			}
			currentTempo = localTempoList.getFirst().getTempo();
			localTempoList.removeFirst();
		}
		if (!errList.isEmpty()) {
			throw new MMLExceptionList(errList);
		}

		return sb.toString();
	}

	private int insertNoteWithTempoMusicQ(StringBuilder sb, List<MMLTempoEvent> localTempoList, int tempoIndex,
			MMLNoteEvent prevNoteEvent, MMLNoteEvent noteEvent, List<MMLEventList> relationPart) {
		MMLNoteEvent divNoteEvent = noteEvent.clone();
		int index = tempoIndex;

		// If endTickOffset crosses a tempo change, check whether it can be inserted in another part
		while ( (localTempoList.size() > index) ) {
			MMLTempoEvent tempoEvent = localTempoList.get(index);
			long tickOffset = tempoEvent.getTickOffset();
			if ( (divNoteEvent.getTickOffset() >= tickOffset) || 
					(tickOffset >= divNoteEvent.getEndTick()) ) {
				// Doesn't cross a tempo change, so don't split
				break;
			}
			// Search the other related parts for a suitable insertion point.
			if (searchRelationPartCanInsertTempo(relationPart, tickOffset)) {
				index++;
				continue;
			}

			int tick = tempoEvent.getTickOffset() - divNoteEvent.getTickOffset();
			MMLNoteEvent partNoteEvent = new MMLNoteEvent(divNoteEvent.getNote(), tick, divNoteEvent.getTickOffset(), divNoteEvent.getVelocity());
			logNoteOverTempoBoundary(tempoEvent);
			try {
				prevNoteEvent = insertRestNoteEvent(sb, prevNoteEvent, partNoteEvent).getPrevNoteEvent();
				sb.append( partNoteEvent.toMMLString(prevNoteEvent) );
			} catch (MMLException e) {
				errList.add(new MMLExceptionList.Entry(eventList, partNoteEvent, e));
			}
			sb.append( tempoEvent.toMMLString() );
			localTempoList.remove(index);

			divNoteEvent.setTick(divNoteEvent.getTick() - tick);
			divNoteEvent.setTickOffset(divNoteEvent.getTickOffset() + tick);
			prevNoteEvent = partNoteEvent;
			if (tempoVZeroCombine) {
				divNoteEvent.setVelocity(0);
			} else {
				sb.append('&');
			}
		}

		if (divNoteEvent.getTick() > 0) {
			try {
				prevNoteEvent = insertRestNoteEvent(sb, prevNoteEvent, divNoteEvent).getPrevNoteEvent();
				sb.append( divNoteEvent.toMMLString(prevNoteEvent) );
			} catch (MMLException e) {
				errList.add(new MMLExceptionList.Entry(eventList, divNoteEvent, e));
			}
		}
		if (noteEvent.getVelocity() != divNoteEvent.getVelocity()) {
			sb.append("v").append(noteEvent.getVelocity());
		}

		return index;
	}

	/**
	 * Checks whether a related part has a spot where the tempo can be inserted
	 * @param relationPart
	 * @param tickOffset
	 * @return
	 */
	private static boolean searchRelationPartCanInsertTempo(List<MMLEventList> relationPart, long tickOffset) {
		if (relationPart != null) {
			for (MMLEventList t : relationPart) {
				MMLNoteEvent e1 = t.searchOnTickOffset(tickOffset);
				if ( (e1 == null) || (e1.getTickOffset() == tickOffset) ) {
					return true;
				}
			}
		}

		return false;
	}
	/**
	 * Checks whether a related part has a note touching this tick
	 * @param relationPart
	 * @param tickOffset
	 * @return
	 */
	private static boolean searchRelationPartOnTick(List<MMLEventList> relationPart, long tickOffset) {
		if (relationPart != null) {
			for (MMLEventList t : relationPart) {
				MMLNoteEvent e1 = t.searchOnTickOffset(tickOffset);
				MMLNoteEvent e2 = t.searchPrevNoteOnTickOffset(tickOffset);
				if ( ((e1 != null) && (e1.getTickOffset() == tickOffset)) ||
						((e2 != null) && (e2.getEndTick() == tickOffset)) ) {
					return true;
				}
			}
		}

		return false;
	}

	/**
	 * Calculates the tick length combined with the related parts
	 * @param relationPart
	 * @return
	 */
	private long totalTickRelationPart(List<MMLEventList> relationPart) {
		long totalTick = eventList.getTickLength();
		if (relationPart != null) {
			for (var t : relationPart) {
				if (totalTick < t.getTickLength()) {
					totalTick = t.getTickLength();
				}
			}
		}
		return totalTick;
	}


	private boolean tickDeltaCheck(int delta) {
		if (delta == 0) {
			return true;
		}
		if (delta < 0) delta = -delta;

		int min = MMLTicks.minimumTick();
		if (delta < min) {
			return false;
		}
		return true;
	}

	/**
	 * Creates the MML string, specifying whether to output tempo. For MusicQ and later. Doesn't insert the tempo if it can go in a related part.
	 * @param localTempoList tempo list
	 * @param relationPart   information on the related parts referenced during tempo correction
	 * @return
	 * @throws MMLExceptionList 
	 */
	public String toMMLStringMusicQ(List<MMLTempoEvent> localTempoList, List<MMLEventList> relationPart) throws MMLExceptionList {
		return toMMLStringMusicQ(localTempoList, relationPart, false);
	}

	public String toMMLStringMusicQ(List<MMLTempoEvent> localTempoList, List<MMLEventList> relationPart, boolean checkDelta) throws MMLExceptionList {
		long totalTick = totalTickRelationPart(relationPart);
		StringBuilder sb = new StringBuilder(STRING_BUILDER_SIZE);
		int tempoIndex = 0;
		while (localTempoList.size() > tempoIndex + 1) {
			if (localTempoList.get(tempoIndex+1).getTickOffset() <= startOffset) {
				localTempoList.remove(tempoIndex);
			} else {
				break;
			}
		}

		// initial note: octave 4, tick 0, offset 0, velocity 8
		MMLNoteEvent prevNoteEvent = new MMLNoteEvent(12*initOct, 0, startOffset, MMLNoteEvent.INIT_VOL);
		for (MMLNoteEvent noteEvent : eventList.getMMLNoteEventList()) {
			// Decide whether to insert tempo MML
			while ( (localTempoList.size() > tempoIndex) ) {
				var tempoEvent = localTempoList.get(tempoIndex);
				int delta = noteEvent.getTickOffset() - tempoEvent.getTickOffset();
				int prevDelta = tempoEvent.getTickOffset() - prevNoteEvent.getEndTick();
				if ( (delta >= 0) ) {
					// Check the distance to the tempo within the rest
					if (!checkDelta || (tickDeltaCheck(delta) && tickDeltaCheck(prevDelta))) {
						prevNoteEvent = insertTempoMML(sb, prevNoteEvent, tempoEvent, true, relationPart);
						currentTempo = localTempoList.get(tempoIndex).getTempo();
						localTempoList.remove(tempoIndex);
					} else {
						tempoIndex++;
					}
				} else {
					break;
				}
			}

			tempoIndex = insertNoteWithTempoMusicQ(sb, localTempoList, tempoIndex, prevNoteEvent, noteEvent, relationPart);
			prevNoteEvent = noteEvent;
		}

		// If tempos remain, append them.
		while (localTempoList.size() > tempoIndex) {
			long tempoTick = localTempoList.get(tempoIndex).getTickOffset();
			if (tempoTick >= totalTick) {
				// Don't add an unnecessary trailing tempo.
				break;
			}
			// If a related part has a note touching this tick, don't insert the tempo into this part
			if (!searchRelationPartOnTick(relationPart, tempoTick)) {
				prevNoteEvent = insertTempoMML(sb, prevNoteEvent, localTempoList.get(tempoIndex), true, relationPart);
				currentTempo = localTempoList.get(tempoIndex).getTempo();
				localTempoList.remove(tempoIndex);
			} else {
				tempoIndex++;
			}
		}
		if (!errList.isEmpty()) {
			throw new MMLExceptionList(errList);
		}

		return sb.toString();
	}

	/**
	 * Don't use V0 joining for notes that span a tempo change; they are simply tied.
	 */
	public MMLBuilder setNoTempoVZeroCombine() {
		this.tempoVZeroCombine = false;
		return this;
	}
}
