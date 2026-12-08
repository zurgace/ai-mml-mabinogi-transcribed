/*
 * Copyright (C) 2014-2023 たんらる
 */

package jp.fourthline.mabiicco.midi;

import static jp.fourthline.mabiicco.AppResource.appText;

import java.util.ArrayList;
import java.util.List;

import jp.fourthline.mabiicco.MabiIccoProperties;
import jp.fourthline.mabiicco.ui.SettingButtonGroupItem;
import jp.fourthline.mmlTools.MMLNoteEvent;

/**
 * Converts multiple MMLNoteEvent lists into a list for a MIDI track.
 *   It differs slightly from how Mabinogi plays it! (never mind)
 *   TODO: the playback method needs a complete overhaul.
 */
public final class MMLMidiTrack {
	private final InstClass inst;
	private final ArrayList<MMLNoteEvent> noteEventList;
	private int attackDelayCorrect = 0;
	private final OverlapMode overlapMode = MabiIccoProperties.getInstance().overlapMode.get();

	public MMLMidiTrack(InstClass inst) {
		this.inst = inst;
		noteEventList = new ArrayList<>();
	}

	public List<MMLNoteEvent> getNoteEventList() {
		return noteEventList;
	}

	public void setAttackDelayCorrect(int attackDelayCorrect) {
		this.attackDelayCorrect = attackDelayCorrect;
	}

	public void clear() {
		noteEventList.clear();
	}

	public void add(List<MMLNoteEvent> list) {
		for (MMLNoteEvent noteEvent : list) {
			addItem(noteEvent.clone());
		}
	}

	private void addItem(MMLNoteEvent addEvent) {
		int targetTick = addEvent.getTickOffset();
		int targetIndex = 0;

		// Attack delay correction
		if (attackDelayCorrect != 0) {
			targetTick += attackDelayCorrect;
			if (targetTick < 0) {
				int tick = addEvent.getTick() + targetTick;
				if (tick <= 0) return;
				targetTick = 0;
				addEvent.setTick(tick);
			}
			addEvent.setTickOffset(targetTick);
		}

		for (MMLNoteEvent noteEvent : noteEventList) {
			if (noteEvent.getTickOffset() > targetTick) {
				break;
			}
			targetIndex++;
			if ( (noteEvent.getTickOffset() == targetTick) && (noteEvent.getNote() == addEvent.getNote())) {
				break;
			}
		}

		addEvent = overlapNote(targetIndex, addEvent);
		if (addEvent != null) {
			noteEventList.add(targetIndex, addEvent);
		}
	}

	public enum OverlapMode implements SettingButtonGroupItem {
		NONE {
			@Override
			public boolean isOverlap(InstClass inst, int note) {
				return false;
			}
		},
		INST {
			@Override
			public boolean isOverlap(InstClass inst, int note) {
				return inst.isOverlap(note);
			}
		},
		ALL {
			@Override
			public boolean isOverlap(InstClass inst, int note) {
				return true;
			}
		};

		private final String name;
		private OverlapMode() {
			this.name = appText("menu.overlap_mode." + super.name().toLowerCase());
		}

		@Override
		public String getButtonName() {
			return this.name;
		}

		public abstract boolean isOverlap(InstClass inst, int note);
	}

	private MMLNoteEvent overlapNote(int targetIndex, MMLNoteEvent addEvent) {
		if (overlapMode.isOverlap(inst, addEvent.getNote())) {
			return addEvent;
		}

		int targetTick = addEvent.getTickOffset();

		// Fix the overlap with the previous note
		if ( targetIndex > 0 ) {
			MMLNoteEvent prevEvent = noteEventList.get( targetIndex - 1 );
			if (addEvent.getNote() == prevEvent.getNote()) {
				if ( prevEvent.getTickOffset() == targetTick ) {
					/* The velocity would come from one note or the other depending on whether there is a tempo, but that isn't handled */
					if (prevEvent.getTick() >= addEvent.getTick()) {
						noteEventList.get(targetIndex-1).setTick(addEvent.getTick());
					}
					return null;

					// 2021/09/18 Tempo is now output to the harmonies and the in-game sound seems to have changed, so the code below is no longer used
					// When the start positions are the same, update with the later note.
					// If there is a tempo command with the previous note, keep the original note.
					// If the later note is V0, update it to an l64 note.
//					if (!MMLTempoEvent.searchEqualsTick(tempoList, targetTick)) {
//						if (addEvent.getVelocity() == 0) {
//							prevEvent.setTick(MMLTicks.minimumTick());
//						}
//						return null;
//					} else {
//						if (prevEvent.getVelocity() == 0) {
//							addEvent.setTick(MMLTicks.minimumTick());
//						}
//						targetIndex--;
//						noteEventList.remove(targetIndex);
//					}
//				} else {
//					trimOverlapNote(prevEvent, addEvent);
				}
			}
		}

		// Fix the overlap with the following note
		if ( targetIndex < noteEventList.size() ) {
			MMLNoteEvent nextEvent = noteEventList.get( targetIndex );
			trimOverlapNote(addEvent, nextEvent);
		}

		return addEvent;
	}

	private void trimOverlapNote(MMLNoteEvent note1, MMLNoteEvent note2) {
		if (note1.getTickOffset() >= note2.getTickOffset()) {
			new AssertionError();
		}
		if (note1.getNote() == note2.getNote()) {
			int tickOverlap = note1.getEndTick() - note2.getTickOffset();
			if (tickOverlap > 0) {
				note1.setTick( note1.getTick() - tickOverlap );
			}
		}
	}
}
