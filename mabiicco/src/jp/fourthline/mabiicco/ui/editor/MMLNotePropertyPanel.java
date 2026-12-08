/*
 * Copyright (C) 2013-2022 たんらる
 */

package jp.fourthline.mabiicco.ui.editor;

import java.awt.Dimension;
import java.awt.Frame;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;
import java.awt.event.KeyAdapter;
import java.awt.event.KeyEvent;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.util.Objects;

import javax.swing.JComboBox;
import javax.swing.JComponent;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JCheckBox;
import javax.swing.JTextField;

import jp.fourthline.mabiicco.AppResource;
import jp.fourthline.mmlTools.MMLEventList;
import jp.fourthline.mmlTools.MMLNoteEvent;
import jp.fourthline.mmlTools.core.TuningBase;

import javax.swing.JSpinner;


/**
 * Panel used in the dialog for editing note properties.
 *
 * onlySelectedNoteOption
 *   TRUE:  change only the selected notes
 * Velocity command (only when onlySelectedNoteOption is FALSE)
 *   FALSE:   also change the following notes to the same velocity as the previous note = remove the velocity command
 *   TRUE:    also change the following notes (insert a velocity command)
 */
public final class MMLNotePropertyPanel extends JPanel implements ActionListener {
	private static final long serialVersionUID = 646262293010195918L;

	private final JSpinner velocityValueField;
	private final JSpinner velocityValueField2;
	private final JCheckBox velocityCheckBox; // velocity command
	private final JCheckBox tuningNoteCheckBox;
	private final JCheckBox onlySelectedNoteOption;
	private final JCheckBox incDecrVelocityEditOption;
	private final JComboBox<TuningBase> tuningBaseList;
	private final MMLNoteEvent[] noteEvent;
	private final MMLEventList eventList;

	private final Dimension prefSize = new Dimension(350, 150);

	// The tuning attribute is editable only if all the given notes have the same tuning attribute
	private boolean enableTuningEdit;

	public void showDialog(Frame parentFrame) {
		int status = JOptionPane.showConfirmDialog(parentFrame, 
				this,
				AppResource.appText("note.properties"),
				JOptionPane.OK_CANCEL_OPTION,
				JOptionPane.PLAIN_MESSAGE);

		if (status == JOptionPane.OK_OPTION) {
			applyProperty();
		}
	}

	/**
	 * Create the panel.
	 */
	public MMLNotePropertyPanel() {
		this(null, null);
	}

	/**
	 * Create the panel.
	 */
	public MMLNotePropertyPanel(MMLNoteEvent[] noteEvent, MMLEventList eventList) {
		super();
		setLayout(null);

		velocityCheckBox = new JCheckBox(AppResource.appText("note.properties.velocity"));
		velocityCheckBox.setBounds(40, 20, 150, 21);
		velocityCheckBox.addActionListener(this);
		add(velocityCheckBox);

		velocityValueField = createNumberSpinner(8, 0, MMLNoteEvent.MAX_VOL, 1, velocityCheckBox);
		velocityValueField.setBounds(240, 20, 70, 19);
		add(velocityValueField);

		onlySelectedNoteOption = new JCheckBox(AppResource.appText("note.properties.onlySelectedNoteOption"));
		onlySelectedNoteOption.setBounds(60, 50, 200, 21);
		onlySelectedNoteOption.addActionListener(this);
		add(onlySelectedNoteOption);

		incDecrVelocityEditOption = new JCheckBox(AppResource.appText("note.properties.incdecr"));
		incDecrVelocityEditOption.setBounds(60, 80, 180, 21);
		incDecrVelocityEditOption.addActionListener(this);
		add(incDecrVelocityEditOption);

		velocityValueField2 = createNumberSpinner(0, -MMLNoteEvent.MAX_VOL, MMLNoteEvent.MAX_VOL, 1, incDecrVelocityEditOption);
		velocityValueField2.setBounds(240, 80, 70, 19);
		add(velocityValueField2);

		tuningNoteCheckBox = new JCheckBox(AppResource.appText("note.properties.tuning"));
		tuningNoteCheckBox.setBounds(40, 110, 180, 21);
		tuningNoteCheckBox.addActionListener(this);
		add(tuningNoteCheckBox);

		tuningBaseList = new JComboBox<>(TuningBase.values());
		tuningBaseList.setBounds(240, 110, 70, 21);
		addMousePressEnableAction(tuningBaseList, tuningNoteCheckBox);
		tuningBaseList.setMaximumRowCount(3);   // workaround for JComboBox performance degradation
		add(tuningBaseList);

		this.noteEvent = noteEvent;
		this.eventList = eventList;
		setNoteEvent();
		updateView();
	}

	/**
	 * When the component is clicked, enables the related checkbox if it can be enabled.
	 * @param t
	 * @param checkBox
	 */
	private void addMousePressEnableAction(JComponent t, JCheckBox checkBox) {
		assert(checkBox != null);
		t.addMouseListener( new MouseAdapter() {
			@Override
			public void mousePressed(MouseEvent e) {
				if (checkBox.isEnabled()) {
					checkBox.setSelected(true);
					t.requestFocus();
					updateView();
				}
			}
		});
	}

	private JSpinner createNumberSpinner(int initial, int min, int max, int step, JCheckBox checkBox) {
		JSpinner obj = NumberSpinner.createSpinner(initial, min, max, step);
		JTextField t = ((JSpinner.DefaultEditor) obj.getEditor()).getTextField();
		addMousePressEnableAction(t, checkBox);
		t.addKeyListener( new KeyAdapter() {
			@Override
			public void keyTyped(KeyEvent e) {
				e.consume();
				char c = e.getKeyChar();
				int value = Integer.parseInt(t.getText());
				if (Character.isDigit(c)) {
					value = Integer.parseInt(t.getText()+c);
				} else if (c == '-') {
					value = (value < 0) ? value : -value;
				} else if (c == '+') {
					value = (value < 0) ? -value : value;
				} else {
					return;
				}
				while ( (value < min) || (value > max) ) {
					value = Integer.parseInt(Integer.toString(value).substring(1));
				}
				t.setText(Integer.toString(value));
			}
		});

		return obj;
	}

	private void setNoteEvent() {
		if (noteEvent == null) {
			return;
		}

		// Tuning note
		TuningBase first = noteEvent[0].getTuningBase();
		if (first != null) {
			tuningNoteCheckBox.setSelected(true);
			tuningBaseList.setSelectedItem(first);
		} else {
			tuningNoteCheckBox.setSelected(false);
		}
		enableTuningEdit = true;
		for (MMLNoteEvent note : noteEvent) {
			if (!Objects.equals(first, note.getTuningBase())) {
				enableTuningEdit = false;
				break;
			}
		}

		MMLNoteEvent prevNote = eventList.searchPrevNoteOnTickOffset(noteEvent[0].getTickOffset());
		int velocity = noteEvent[0].getVelocity();
		velocityValueField.setValue(velocity);
		velocityCheckBox.setSelected((prevNote == null) || (prevNote.getVelocity() != velocity));
	}

	/**
	 * Applies the panel's settings to the notes.
	 */
	public void applyProperty() {
		int incDecrValue = ((Integer) velocityValueField2.getValue()).intValue();
		for (MMLNoteEvent targetNote : noteEvent) {
			Integer value = (Integer) velocityValueField.getValue();
			if (onlySelectedNoteOption.isSelected()) {
				if (!incDecrVelocityEditOption.isSelected()) {
					// Change the velocity of the selected notes only
					targetNote.setVelocity(value.intValue());
				} else {
					// Change the velocity by the increment/decrement amount
					targetNote.setVelocity( targetNote.getVelocity() + incDecrValue );
				}
			} else {
				// Update the following notes too via the velocity command
				if (velocityCheckBox.isSelected()) {
					eventList.setVelocityCommand(targetNote, value.intValue());
				} else {
					eventList.unsetVelocityCommand(targetNote);
				}
			}

			// If the tuning setting is enabled, update the tuning attribute too.
			if (tuningNoteCheckBox.isEnabled()) {
				TuningBase base = tuningBaseList.getItemAt(tuningBaseList.getSelectedIndex());
				targetNote.setTuningNote( tuningNoteCheckBox.isSelected() ? base : null );
			}
		}
	}

	private void updateView() {
		boolean velocityCommand = velocityCheckBox.isSelected();
		boolean onlySelect = onlySelectedNoteOption.isSelected();
		boolean incrDecrValue = incDecrVelocityEditOption.isSelected();

		// Velocity command checkbox
		velocityCheckBox.setEnabled( !onlySelect );

		// Velocity input field
		velocityValueField.setEnabled( (velocityCommand && !onlySelect) || (!incrDecrValue && (velocityCommand || onlySelect)) );

		// Increment/decrement checkbox
		incDecrVelocityEditOption.setEnabled( onlySelect );

		// Increment/decrement input field
		velocityValueField2.setEnabled( onlySelect && incrDecrValue );

		// Tuning checkbox
		tuningNoteCheckBox.setEnabled(enableTuningEdit);
		tuningBaseList.setEnabled( (enableTuningEdit && tuningNoteCheckBox.isSelected()) );
	}

	@Override
	public Dimension getPreferredSize() {
		return prefSize;
	}

	@Override
	public void actionPerformed(ActionEvent e) {
		updateView();
	}
}
