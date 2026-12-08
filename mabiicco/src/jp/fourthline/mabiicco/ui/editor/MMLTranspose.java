/*
 * Copyright (C) 2022-2024 たんらる
 */

package jp.fourthline.mabiicco.ui.editor;

import java.awt.BorderLayout;
import java.awt.Frame;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import javax.swing.BoxLayout;
import javax.swing.ButtonGroup;
import javax.swing.JRadioButton;

import jp.fourthline.mabiicco.AppResource;
import jp.fourthline.mabiicco.midi.MabiDLS;
import jp.fourthline.mabiicco.ui.IMMLManager;
import jp.fourthline.mabiicco.ui.UIUtils;


public final class MMLTranspose extends AbstractNumberDialogAction {

	/**
	 * Static so that the previous setting carries over to later uses.
	 */
	private static int selectedIndex = 0;
	private static final List<RangeMode> modeList;

	static {
		List<RangeMode> list = Arrays.asList(RangeMode.values());

		// Reverse the order so that the default is ALL_TRACK.
		Collections.reverse(list);
		modeList = list;
	}

	private final List<JRadioButton> buttons = new ArrayList<>();
	private final IMMLManager mmlManager;

	/**
	 * Creates the transpose dialog.
	 * @param parentFrame
	 * @param mmlManager
	 */
	public MMLTranspose(Frame parentFrame, IMMLManager mmlManager) {
		super(parentFrame,
				AppResource.appText("edit.transpose"),
				AppResource.appText("edit.transpose.text"),
				0, -12, 12, 1);

		this.mmlManager = mmlManager;

		var panel = UIUtils.createTitledPanel("edit.transpose.range", null);
		panel.setLayout(new BoxLayout(panel, BoxLayout.Y_AXIS));
		ButtonGroup bg = new ButtonGroup();
		for (var m : modeList) {
			var button = new JRadioButton(AppResource.appText(m.getButtonName()));
			panel.add(button);
			bg.add(button);
			buttons.add(button);
			button.addActionListener(t -> {
				int index = buttons.indexOf(t.getSource());
				selectedIndex = index;
			});
		}

		buttons.get(selectedIndex).setSelected(true);

		cPanel.add(panel, BorderLayout.SOUTH);
	}

	@Override
	public void apply(int v) {
		if (v == 0) {
			return;
		}

		var mode = modeList.get(selectedIndex);
		mode.action(mmlManager, (trackIndex, partIndex) -> {
			var track = mmlManager.getMMLScore().getTrack(trackIndex);

			// Check whether the instrument type can be transposed. Normal percussion can't; the xylophone can.
			if (MabiDLS.getInstance().getInstByProgram(track.getProgram()).getType().allowTranspose()) {
				var part = track.getMMLEventAtIndex(partIndex);
				part.transpose(v);
			}
		});

		mmlManager.updateActivePart(true);
	}
}
