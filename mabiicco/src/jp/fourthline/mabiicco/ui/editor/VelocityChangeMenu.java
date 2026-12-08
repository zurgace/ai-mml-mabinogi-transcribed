/*
 * Copyright (C) 2017-2018 たんらる
 */

package jp.fourthline.mabiicco.ui.editor;

import static jp.fourthline.mabiicco.AppResource.appText;

import java.awt.BorderLayout;
import java.util.function.Consumer;
import java.util.function.Supplier;

import javax.swing.JButton;
import javax.swing.JMenu;
import javax.swing.JPanel;
import javax.swing.JPopupMenu;
import javax.swing.JSlider;


/**
 * Changes the velocity from a popup menu.
 */
public final class VelocityChangeMenu {

	private final JSlider slider = new JSlider(0, 15, 8);
	private final JMenu menu = new JMenu(appText("edit.velocity"));
	private final JButton applyButton = new JButton(appText("edit.apply"));
	private final JButton cancelButton = new JButton(appText("edit.cancel"));
	private final JButton selectedApplyButton = new JButton(appText("edit.selected_apply"));

	/**
	 * @param parent parent to register the menu with
	 * @param getter getter for the default value
	 * @param setter setter for applying the value
	 */
	public VelocityChangeMenu(JPopupMenu parent, Supplier<Integer> getter, Consumer<Integer> setter, Consumer<Integer> selectedSetter) {
		slider.setSnapToTicks(true);
		slider.setPaintTicks(true);
		slider.setMinorTickSpacing(1);
		slider.setMajorTickSpacing(3);
		slider.setPaintLabels(true);

		applyButton.addActionListener(t -> {
			setter.accept(slider.getValue());
			parent.setVisible(false);
		});
		cancelButton.addActionListener(t -> {
			parent.setVisible(false);
		});
		selectedApplyButton.addActionListener( t -> {
			selectedSetter.accept(slider.getValue());
			parent.setVisible(false);
		});

		JPanel p1 = new JPanel();
		p1.add(applyButton);
		p1.add(selectedApplyButton);
		p1.add(cancelButton);

		JPanel p2 = new JPanel(new BorderLayout());
		p2.add(slider, BorderLayout.CENTER);

		JPanel p3 = new JPanel(new BorderLayout());
		p3.add(p2, BorderLayout.NORTH);
		p3.add(p1, BorderLayout.CENTER);

		menu.add(p3);
		parent.add(menu);
	}

	public void setValue(int v) {
		slider.setValue(v);
	}
}
