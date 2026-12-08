/*
 * Copyright (C) 2014 たんらる
 */

package jp.fourthline.mabiicco;

/**
 * Interface for file operations.
 */
public interface IFileState {
	boolean isModified();
	boolean canUndo();
	boolean canRedo();
	void saveState();
	void revertState();

	void setOriginalBase();
	void setFileStateObserver(IFileStateObserver observer);
}
