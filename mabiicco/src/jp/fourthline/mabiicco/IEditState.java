/*
 * Copyright (C) 2014-2025 たんらる
 */

package jp.fourthline.mabiicco;

import java.awt.Point;

import jp.fourthline.mabiicco.ui.editor.EditTool;

/**
 * Interface for editing operations.
 */
public interface IEditState {
	boolean hasSelectedNote();
	boolean canPaste();
	void paste(long startTick);
	void selectedCut();
	void selectedCopy();
	void selectedDelete();
	void noteProperty();
	void selectAll();
	void selectPreviousAll();
	void selectAfterAll();
	void selectAllSamePitch();
	void setTempMute(boolean mute);
	void setTempMuteAll();
	void convertTuplet();

	/** Checks whether multiple consecutive notes are selected */
	boolean hasSelectedMultipleConsecutiveNotes();

	/** Removes the rests between notes */
	void removeRestsBetweenNotes();

	void octaveUp();
	void octaveDown();

	void notesModifyVelocity(Point point, boolean inc);

	void setEditStateObserver(IEditStateObserver observer);

	/** Changes the edit tool */
	void changeEditTool(EditTool tool);
}
