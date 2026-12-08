/*
 * Copyright (C) 2024 たんらる
 */

package jp.fourthline.mabiicco;

import java.awt.Container;
import java.beans.PropertyChangeEvent;
import java.beans.PropertyChangeListener;
import java.io.File;

import javax.swing.JFileChooser;
import javax.swing.JScrollPane;
import javax.swing.JTable;

import sun.swing.FilePane;

/**
 * File chooser that defaults to the Details view
 *   - If the UI changes, recreate the object from scratch.
 */
public final class FixFileChooser extends JFileChooser implements PropertyChangeListener {
	private static final long serialVersionUID = -346484285443111970L;

	private static final String VIEW_TYPE_DETAILS = "viewTypeDetails";
	private static final String VIEW_TYPE = "viewType";

	private final JTable detailsTable;

	public FixFileChooser() {
		super();
		viewDetails();
		detailsTable = findChildComponent(this, JTable.class);

		// Also fix the name column width when switching from List view to Details view.
		addViewTypeAction();
	}

	private void viewDetails() {
		var detailsAction = getActionMap().get(VIEW_TYPE_DETAILS);
		if (detailsAction != null) {
			detailsAction.actionPerformed(null);
		}
	}

	private <T> T findChildComponent(Container container, Class<T> cls) {
		for (var c : container.getComponents()) {
			if (cls.isInstance(c)) {
				return cls.cast(c);
			} else if (c instanceof Container ct) {
				var cc = findChildComponent(ct, cls);
				if (cc != null) {
					return cc;
				}
			}
		}
		return null;
	}

	@Override
	public void setCurrentDirectory(File dir) {
		super.setCurrentDirectory(dir);
		fixNameColumnWidth();
	}

	/**
	 * Workaround for the Name column becoming narrow after changing directory.
	 */
	private void fixNameColumnWidth() {
		if (detailsTable != null) {
			if (detailsTable.getParent().getParent() instanceof JScrollPane sc) {
				// With few entries, the scrollbar show/hide is decided at a different time and the viewport width is stale, so always show it.
				sc.setVerticalScrollBarPolicy(JScrollPane.VERTICAL_SCROLLBAR_ALWAYS);
			}
			int viewWidth = detailsTable.getParent().getSize().width;
			int tableWidth = detailsTable.getPreferredSize().width;
			if (tableWidth < viewWidth) {
				var nameCol = detailsTable.getColumnModel().getColumn(0);
				nameCol.setPreferredWidth(nameCol.getPreferredWidth() + viewWidth - tableWidth);
			}
		}
	}

	private void addViewTypeAction() {
		var filePane = findChildComponent(this, FilePane.class);
		if (filePane != null) {
			filePane.addPropertyChangeListener(VIEW_TYPE, this);
		}
	}

	@Override
	public void propertyChange(PropertyChangeEvent evt) {
		// Also adjust the width when switching List -> Details.
		if (evt.getNewValue().equals(FilePane.VIEWTYPE_DETAILS)) {
			fixNameColumnWidth();
		}
	}
}
