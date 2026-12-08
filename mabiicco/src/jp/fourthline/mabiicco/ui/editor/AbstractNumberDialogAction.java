/*
 * Copyright (C) 2022-2024 たんらる
 */

package jp.fourthline.mabiicco.ui.editor;

import java.awt.BorderLayout;
import java.awt.Frame;

import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JSpinner;

import jp.fourthline.mabiicco.ui.UIUtils;


public abstract sealed class AbstractNumberDialogAction permits MMLTranspose, UserViewWidthDialog {
	protected final Frame parentFrame;
	private final String title;
	protected final JPanel cPanel;
	private final JSpinner spinner;

	/**
	 * Shows a dialog with a single number-input spinner, then runs the action.
	 * @param parentFrame  parent Frame
	 * @param title        title
	 * @param message      message shown in the dialog
	 * @param initial      initial value
	 * @param min          minimum value
	 * @param max          maximum value
	 * @param step         step size
	 */
	protected AbstractNumberDialogAction(Frame parentFrame, String title, String message, int initial, int min, int max, int step) {
		this.parentFrame = parentFrame;
		this.title = title;

		JPanel panel = new JPanel();
		panel.add(new JLabel(message));
		spinner = NumberSpinner.createSpinner(initial, min, max, step);
		spinner.setFocusable(false);
		UIUtils.setDefaultFocus(spinner);
		panel.add(spinner);
		cPanel = new JPanel(new BorderLayout());
		cPanel.add(panel, BorderLayout.CENTER);
	}

	public void showDialog() {
		int status = JOptionPane.showConfirmDialog(parentFrame, cPanel, title, JOptionPane.OK_CANCEL_OPTION);
		if (status == JOptionPane.OK_OPTION) {
			int v = ((Integer) spinner.getValue()).intValue();
			apply(v);
		}
	}

	/**
	 * Called when the OK button is pressed
	 * @param v
	 */
	public abstract void apply(int v);
}
