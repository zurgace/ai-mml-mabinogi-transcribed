/*
 * Copyright (C) 2013-2025 たんらる
 */

package jp.fourthline.mabiicco.ui;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.Point;
import java.awt.Rectangle;
import java.awt.Stroke;
import java.util.List;

import javax.swing.JPanel;
import javax.swing.JViewport;
import javax.swing.event.MouseInputListener;

import jp.fourthline.mabiicco.AppResource;
import jp.fourthline.mabiicco.MabiIccoProperties;
import jp.fourthline.mabiicco.midi.InstClass;
import jp.fourthline.mabiicco.midi.MabiDLS;
import jp.fourthline.mabiicco.ui.color.ColorManager;
import jp.fourthline.mabiicco.ui.color.ColorSet;
import jp.fourthline.mabiicco.ui.color.ScaleColor;
import jp.fourthline.mmlTools.MMLEventList;
import jp.fourthline.mmlTools.MMLNoteEvent;
import jp.fourthline.mmlTools.MMLScore;
import jp.fourthline.mmlTools.MMLTrack;
import jp.fourthline.mmlTools.Measure;
import jp.fourthline.mmlTools.TimeSignature;
import jp.fourthline.mmlTools.core.MMLTicks;
import jp.fourthline.mmlTools.core.MMLException;


/**
 * View that displays the piano roll.
 */
public final class PianoRollView extends JPanel {
	private static final long serialVersionUID = -7229093886476553295L;

	public static final int OCTNUM = 9;

	/**
	 * Note display height
	 */
	public enum NoteHeight implements SettingButtonGroupItem {
		H6(6), H8(8), H10(10), H12(12), H14(14);
		private final int h;
		NoteHeight(int height) {
			this.h = height;
		}
		@Override
		public String getButtonName() {
			return h + "px";
		}
	}

	private NoteHeight noteHeight = NoteHeight.H10;
	public int getNoteHeight() {
		return noteHeight.h;
	}

	public void setNoteHeight(NoteHeight nh) {
		noteHeight = nh;
	}

	public int getTotalHeight() {
		return (12*OCTNUM*noteHeight.h)+noteHeight.h;
	}

	private double wideScale = 6; // piano roll zoom ratio (1-6)

	private JViewport viewport;
	private IMMLManager mmlManager;

	private long sequencePosition = 0;
	private long runningSequencePosition = 0;

	// For checking the drawing position (tick based)
	private long startViewTick;
	private long endViewTick;

	// Selected note events
	private List<MMLNoteEvent> selectNoteList;

	// Note info display option
	private MMLNoteEvent paintNoteInfo = null;

	// Selection rectangle
	private Rectangle selectingRect;

	// draw valid range
	private InstClass relativeInst;

	// Scale display color
	private ScaleColor scaleColor = ScaleColor.C_MAJOR;

	// pitch range border
	private static final Color pitchRangeBorderColor = Color.RED;

	public void setScaleColor(ScaleColor scaleColor) {
		this.scaleColor = scaleColor;
	}

	private static final ColorSet noSoundColor = ColorSet.create(new Color(0.9f, 0.8f, 0.8f), new Color(180, 150, 150));
	private static final ColorSet outRangeColor = ColorSet.create(new Color(230, 204, 204), new Color(180, 150, 150));

	private static final ColorSet barBorder = ColorSet.create(new Color(0.5f, 0.5f, 0.5f));
	private static final ColorSet darkBarBorder = ColorSet.create(new Color(0.3f, 0.2f, 0.3f));

	private static final ColorSet shadowColor = ColorSet.create(Color.GRAY, Color.DARK_GRAY);

	private static final ColorSet START_OFFSET_COLOR = ColorSet.create(new Color(0.9f, 0.8f, 0.8f), new Color(180, 150, 150));
	private static final ColorSet seqBarColor = ColorSet.create(Color.RED);
	private static final ColorSet vStrColor = ColorSet.create(Color.DARK_GRAY);

	private static final int DRAW_START_MARGIN = 192;

	private final MabiIccoProperties properties = MabiIccoProperties.getInstance();

	public enum PaintMode {
		ALL_TRACK("paintMode.all_track"), 
		ACTIVE_TRACK("paintMode.active_track"),
		ACTIVE_PART("paintMode.active_part");

		private final String resourceName;
		PaintMode(String name) {
			resourceName = AppResource.appText(name);
		}
		public String toString() {
			return resourceName;
		}
	}
	private PaintMode paintMode = PaintMode.ALL_TRACK;

	public PaintMode getPaintMode() {
		return paintMode;
	}

	public void setPaintMode(PaintMode mode) {
		paintMode = mode;
	}

	/**
	 * Create the panel.
	 */
	public PianoRollView() {
		super();
		setPreferredSize(new Dimension(0, getTotalHeight()));
		this.noteHeight = properties.pianoRollNoteHeight.get();
		this.scaleColor = properties.scaleColor.get();
		setSequenceTick(0);
	}

	/**
	 * Registers the mouse input listener used for editing on the piano roll.
	 * @param listener  the MMLEditor that handles editing.
	 */
	public void addMouseInputListener(MouseInputListener listener) {
		this.addMouseListener(listener);
		this.addMouseMotionListener(listener);
	}

	public void setViewportAndParent(JViewport viewport, IMMLManager mmlManager) {
		this.viewport = viewport;
		this.mmlManager = mmlManager;
	}

	public void setSelectNote(List<MMLNoteEvent> list) {
		selectNoteList = list;
	}

	public void setPaintNoteInfo(MMLNoteEvent note) {
		paintNoteInfo = note;
	}

	public void setSelectingArea(Rectangle rect) {
		selectingRect = rect;
	}

	public int getNewWidth() {
		updateViewWidthTrackLength();
		return Math.max(getWidth(), getPreferredSize().width);
	}

	/**
	 * Sets the width to fit the contents of the current track.
	 */
	private void updateViewWidthTrackLength() {
		MMLScore mmlScore = mmlManager.getMMLScore();
		long tickLength = mmlScore.getTotalTickLengthWithAll();
		long userTickLength = TimeSignature.measureToTick(mmlScore, mmlScore.getUserViewMeasure());
		try {
			// Add a 12-measure margin at the end.
			int t1 = MMLTicks.getTick("1");
			tickLength += t1*12;
			tickLength -= tickLength % t1;
			tickLength += mmlManager.getActiveMMLPartStartOffset();
		} catch (MMLException e) {
			e.printStackTrace();
		}
		int width = convertTicktoX(tickLength);
		int userWidth = convertTicktoX(userTickLength);
		if (width < userWidth) {
			width = userWidth;
		}

		var dim = getPreferredSize();
		var height = getTotalHeight();
		if ((dim.width != width) || (dim.height != height)) {
			super.setPreferredSize(new Dimension(width, height));
		}
		revalidate();
	}

	/**
	 * Sets the horizontal zoom scale of the piano roll.
	 * @param scale
	 */
	public void setWideScale(double scale) {
		if ( (scale > 6.0) || (scale < 0.1) ) {
			return;
		}
		// Adjust the display width after zooming.
		this.wideScale = scale;
		updateViewWidthTrackLength();
	}

	/**
	 * Scrolls the viewport if point is outside the visible area.
	 * point is clamped to the visible area.
	 * @param point
	 */
	public void onViewScrollPoint(Point point) {
		int y = point.y;
		int y1 = viewport.getViewPosition().y;
		int y2 = y1 + viewport.getHeight() - noteHeight.h;
		int x = viewport.getViewPosition().x;
		if (x + viewport.getWidth() < point.x) {
			x++;
		}

		if (y < y1) {
			// up-scroll
			y1 -= noteHeight.h;
			if (y1 < 0) {
				y1 = 0;
			}
			y = y1;
		} else if (y > y2) {
			// down-scroll
			y1 += noteHeight.h;
			if (y1 > getHeight() - viewport.getHeight()) {
				y1 = getHeight() - viewport.getHeight();
				y = y2;
			} else {
				y = y2 + noteHeight.h;
			}
		}

		viewport.setViewPosition(new Point(x, y1));
		point.y = y;
	}

	public double getWideScale() {
		return this.wideScale;
	}

	public long convertXtoTick(int x) {
		return (long)(x * wideScale);
	}

	public int convertTicktoX(long tick) {
		return (int)(tick / wideScale);
	}

	/**
	 * Converts a y coordinate on the panel to a note number.
	 * @param y
	 * @return
	 */
	public int convertY2Note(int y) {
		if (y < 0) y = 0;
		int note = (OCTNUM*12-(y/noteHeight.h)) -1;
		if (note < -1) note = -1;

		return note;
	}

	/**
	 * Converts a note number to a y coordinate on the panel.
	 * @param note
	 * @return
	 */
	public int convertNote2Y(int note) {
		int y = OCTNUM*12 - note - 1;
		y *= noteHeight.h;
		return y;
	}

	public long getSequencePosition() {
		return sequencePosition;
	}

	public int getSequenceX() {
		return convertTicktoX( sequencePosition );
	}

	public void updateRunningSequencePosition() {
		runningSequencePosition = MabiDLS.getInstance().getSequencer().getTickPosition();
	}

	public long getSequencePlayPosition() {
		long position = sequencePosition;
		if (MabiDLS.getInstance().getSequencer().isRunning()) {
			return runningSequencePosition;
		}

		return position;
	}

	public void setSequenceTick(long tick) {
		if (!MabiDLS.getInstance().getSequencer().isRunning()) {
			if (tick < 0) {
				tick = 0;
			}
			sequencePosition = tick;
		}
	}

	/**
	 * Updates the tick value of the current drawing position.
	 */
	private void updateViewTick() {
		double x = viewport.getViewPosition().getX();
		double width = viewport.getExtentSize().getWidth();
		startViewTick = convertXtoTick((int)x);
		endViewTick = convertXtoTick((int)(x + width));
	}

	private boolean showAllVelocity = false;

	/**
	 * 1 octave = 12 x 6
	 * 9 octaves = 648
	 */
	@Override
	public void paintComponent(Graphics g) {
		super.paintComponent(g);
		showAllVelocity = properties.showAllVelocity.get();
		updateViewTick();
		int height = getTotalHeight();

		// FIXME: maybe this should be narrowed down?
		updateViewWidthTrackLength();
		int startOffsetX = convertTicktoX(mmlManager.getActiveMMLPartStartOffset());

		Graphics2D g2 = (Graphics2D)g.create();
		UIUtils.setRenderingHint(g2);
		for (int i = 0; i <= OCTNUM; i++) {
			paintOctPianoLine(g2, i, startOffsetX);
		}

		paintMeasure(g2);
		paintPitchRangeBorder(g2);

		paintOtherTrack(g2);
		paintActiveTrack(g2);
		paintSelectedNote(g2);
		paintNoteInfo(g2);
		paintSelectingArea(g2);
		paintSequenceLine(g2, height);

		// Fill any remaining area
		if (height < getHeight()) {
			g2.setColor(Color.LIGHT_GRAY);
			g2.fillRect(0, height+1, getWidth(), getHeight() - height);
		}

		g2.dispose();
	}

	private void paintOctPianoLine(Graphics2D g, int pos, int startOffsetX) {
		int startY = 12 * noteHeight.h * pos;
		int octave = OCTNUM - pos - 1;
		int yLimit = getTotalHeight();

		// Grid
		int width = getWidth();
		for (int i = 0; i < 12; i++) {
			int y = startY + i*noteHeight.h;
			if (y > yLimit) return;
			int line = octave*12 + (11-i);
			Color fillColor = scaleColor.getColor(i);
			if (!properties.enableEdit.get()) {
				// Don't show the boundary in edit mode
			} else if (properties.viewRange.get() && !relativeInst.checkPitchRange(line)) {
				fillColor = outRangeColor.get();
			} else if ( (properties.instAttr.get()) && (!relativeInst.isValid(line)) ) {
				fillColor = noSoundColor.get();
			}
			g.setColor(fillColor);
			g.fillRect(0, y, width, noteHeight.h);
			g.setColor(START_OFFSET_COLOR.get());
			g.fillRect(0, y, startOffsetX, noteHeight.h);
			if (i == 0) {
				g.setColor(darkBarBorder.get());
			} else {
				g.setColor(ScaleColor.BORDER_COLOR);
			}
			g.drawLine(0, y, width, y);
		}
		g.setColor(darkBarBorder.get());
		g.drawLine(0, 12*noteHeight.h+startY, width, 12*noteHeight.h+startY);
	}

	private void paintPitchRangeBorder(Graphics2D g) {
		if (!properties.enableEdit.get()) {
			// Don't show the boundary in edit mode
		} else if (properties.viewRange.get()) {
			int width = getWidth();
			int y1 = convertNote2Y(relativeInst.getLowerNote()-1);
			int y2 = convertNote2Y(relativeInst.getUpperNote());
			g.setColor(pitchRangeBorderColor);
			g.drawLine(0, y1, width, y1);
			g.drawLine(0, y2, width, y2);
		}
	}

	void paintSequenceLine(Graphics2D g, int height) {
		long position = getSequencePlayPosition();
		int x = convertTicktoX(position);
		g.setColor(seqBarColor.get());
		g.drawLine(x, 0, x, height);
	}

	/**
	 * Draws the guide lines.
	 */
	private static final float[] dash = { 2.0f, 4.0f };
	private static final BasicStroke dashStroke = new BasicStroke(1.0f, 
			BasicStroke.CAP_BUTT, 
			BasicStroke.JOIN_MITER, 
			10.0f, 
			dash, 
			0.0f);
	private void paintHalfMeasure(Graphics2D g, int offset, int w) {
		int y = getTotalHeight();
		Stroke oldStroke = g.getStroke();
		g.setStroke(dashStroke);
		g.setColor(barBorder.get());

		int step = w;
		while (step >= 32) {
			step /= 2;
		}
		for (int x = offset + step; x < (offset + w); x+=step) {
			g.drawLine(x, 0, x, y);
		}

		g.setStroke(oldStroke);
	}

	private static final BasicStroke boldStroke = new BasicStroke(2.0f);
	private static final BasicStroke dottedStroke = new BasicStroke( 1.0f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10.0f, new float[] { 4.0f, 2.0f }, 0.0f );
	void drawBarLine(Graphics2D g, int measure, int x, int height) {
		Stroke backup = g.getStroke();
		var type = mmlManager.getMMLScore().getBarLineTypeMap().get(measure);
		if (type != null) {
			switch (type) {
			case BOLD:
				g.setStroke(boldStroke);
				break;
			case DOTTED:
				g.setStroke(dottedStroke);
				break;
			case DOUBLE:
				g.drawLine(x-1, 0, x-1, height);
				x++;
				break;
			case FINAL:
				g.drawLine(x-2, 0, x-2, height);
				x++;
				g.setStroke(boldStroke);
				break;
			default:
				break;
			}
		}
		g.drawLine(x, 0, x, height);
		g.setStroke(backup);
	}

	/**
	 * Draws the measure lines.
	 */
	private void paintMeasure(Graphics2D g) {
		MMLScore score = mmlManager.getMMLScore();
		int beatCount = 0;
		int totalTick = 0;
		int y = getTotalHeight();

		var measure = new Measure(score, (int) startViewTick);
		totalTick = measure.measuredTick();
		int numTime = measure.getNumTime();
		int beatTick = measure.getBeatTick();

		while (totalTick <= endViewTick) {
			if (totalTick >= startViewTick-beatTick) {
				int x = convertTicktoX(totalTick);
				if (beatCount%numTime == 0) {
					g.setColor(darkBarBorder.get());
					drawBarLine(g, measure.getMeasure(), x, y);
				} else {
					g.setColor(barBorder.get());
					g.drawLine(x, 0, x, y);
				}
				paintHalfMeasure(g, x, convertTicktoX(beatTick));
			}

			totalTick += beatTick;
			beatCount++;
			if (beatCount >= numTime) {
				beatCount = 0;
				measure = new Measure(score, totalTick);
				numTime = measure.getNumTime();
				beatTick = measure.getBeatTick();
			}
		}
	}

	private void drawNote(Graphics2D g, MMLNoteEvent noteEvent, Color rectColor, Color fillColor, boolean drawOption, MMLNoteEvent prevNote) {
		int note = noteEvent.getNote();
		int tick = noteEvent.getTick();
		int offset = noteEvent.getTickOffset();
		int x = convertTicktoX(offset);
		int y = convertNote2Y(note) +1;
		int width = convertTicktoX(tick) -1;
		int height = noteHeight.h-2;
		if (width > 1) width--;

		if (drawOption) {
			// shadow
			UIUtils.drawRect(g, shadowColor.get(), shadowColor.get(), x+2, y+2, width, height);
		}
		UIUtils.drawRect(g, rectColor, fillColor, x, y, width, height);

		if (drawOption) {
			// Draw the velocity.
			int velocity = noteEvent.getVelocity();
			if ( showAllVelocity || (prevNote == null) || (prevNote.getVelocity() != velocity) ) {
				String s = "V" + velocity;
				g.setColor(vStrColor.get());
				g.drawString(s, x, y);
			}
		}
	}

	/**
	 * Checks whether the note event is within the current view range.
	 * @param noteEvent
	 * @return  0: within the view range, -1: before it, +1: after it
	 */
	public int isValidDrawNote(MMLNoteEvent noteEvent) {
		if ( (noteEvent.getEndTick() < startViewTick) && (noteEvent.getTickOffset() < startViewTick - DRAW_START_MARGIN) ) {
			return -1;
		}
		if (noteEvent.getTickOffset() > endViewTick) {
			return 1;
		}
		return 0;
	}

	/**
	 * Draws the roll for an MMLEvent list.
	 * @param g
	 * @param mmlPart
	 */
	private void paintMMLPart(Graphics2D g, List<MMLNoteEvent> mmlPart, Color rectColor, Color fillColor, boolean drawOption) {
		MMLNoteEvent prevNote = new MMLNoteEvent(0, 0, 0, MMLNoteEvent.INIT_VOL);
		Color tempMuteColor = ColorManager.defaultColor().getUnusedFillColor();

		// Draw only the current view range.
		for (MMLNoteEvent noteEvent : mmlPart) {
			int t = isValidDrawNote(noteEvent);
			if (t < 0) {
				prevNote = noteEvent;
				continue;
			} else if (t > 0) {
				break;
			}

			drawNote(g, noteEvent, rectColor, noteEvent.isMute() ? tempMuteColor : fillColor, drawOption, prevNote);
			prevNote = noteEvent;
		}
	}

	/**
	 * Draws the roll for one track. (The active track is not drawn)
	 * @param g
	 * @param index track index
	 */
	private void paintMMLTrack(Graphics2D g, int index, MMLTrack track) {
		if (!track.isVisible()) {
			return;
		}

		boolean[] instEnable = InstClass.getEnablePartByProgram(track.getProgram());
		boolean[] songExEnable = InstClass.getEnablePartByProgram(track.getSongProgram());
		MMLEventList activePart = mmlManager.getActiveMMLPart();

		int colorIndex = 0;
		int count = track.getMMLEventList().size();
		for (int i = 0; i < count; i++) {
			MMLEventList targetPart = track.getMMLEventAtIndex(i);
			if (targetPart == activePart) {
				colorIndex++;
				continue;
			}
			Color rectColor = ColorManager.defaultColor().getPartRectColor(index, colorIndex);
			Color fillColor = ColorManager.defaultColor().getPartFillColor(index, colorIndex);
			if ( !instEnable[i] && !songExEnable[i] ) {
				fillColor = ColorManager.defaultColor().getUnusedFillColor();
			} else {
				colorIndex++;
			}
			paintMMLPart(g, targetPart.getMMLNoteEventList(), rectColor, fillColor, false);
		}
	}

	private void paintActiveTrack(Graphics2D g) {
		int trackIndex = mmlManager.getActiveTrackIndex();
		if (paintMode != PaintMode.ACTIVE_PART) {
			paintMMLTrack(g, trackIndex, mmlManager.getMMLScore().getTrack(trackIndex));
		}
		MMLEventList activePart = mmlManager.getActiveMMLPart();
		if (activePart != null) {
			Color rectColor = ColorManager.defaultColor().getActiveRectColor(trackIndex);
			Color fillColor = ColorManager.defaultColor().getActiveFillColor(trackIndex);
			paintMMLPart(g, activePart.getMMLNoteEventList(), rectColor, fillColor, true);
		}
	}

	private void paintOtherTrack(Graphics2D g) {
		MMLScore mmlScore = mmlManager.getMMLScore();
		if (paintMode != PaintMode.ALL_TRACK) {
			return;
		}
		if (mmlScore != null) {
			var activeTrack = mmlManager.getActiveTrack();
			int count = mmlScore.getTrackCount();
			for (int i = 0; i < count; i++) {
				MMLTrack track = mmlScore.getTrack(i);
				if (track != activeTrack) {
					paintMMLTrack(g, i, track);
				}
			}
		}
	}

	private void paintNoteInfo(Graphics2D g) {
		if (paintNoteInfo != null) {
			int offset = paintNoteInfo.getTickOffset() - mmlManager.getActiveMMLPartStartOffset();
			String offsetText = "start = " + offset;
			String lenText = "N/A";
			try {
				lenText = paintNoteInfo.toMMLString();
			} catch (MMLException e) {}
			lenText =  paintNoteInfo.getTick() + ": " + lenText;
			int x1 = convertTicktoX(paintNoteInfo.getTickOffset());
			int x2 = convertTicktoX(paintNoteInfo.getEndTick());
			int y = convertNote2Y(paintNoteInfo.getNote())-2;
			g.setColor(Color.WHITE);
			g.drawString(offsetText, x1-1, y-12-1);
			g.drawString(lenText, x2-1, y-1);
			g.drawString(offsetText, x1+1, y-12+1);
			g.drawString(lenText, x2+1, y+1);
			g.setColor(Color.BLUE);
			g.drawString(offsetText, x1, y-12);
			g.drawString(lenText, x2, y);
		}
	}

	private void paintSelectedNote(Graphics2D g) {
		// Draw the selected notes
		if (selectNoteList != null) {
			paintMMLPart(g, selectNoteList, Color.YELLOW, Color.YELLOW, false);
		}
	}

	private void paintSelectingArea(Graphics2D g) {
		if (selectingRect != null) {
			g.setColor(Color.BLUE);
			g.draw(selectingRect);
		}
	}

	public void setRelativeInst(InstClass inst) {
		this.relativeInst = inst;
		repaint();
	}
}
