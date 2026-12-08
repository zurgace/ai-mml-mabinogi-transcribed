/*
 * Copyright (C) 2013-2025 たんらる
 */

package jp.fourthline.mabiicco;

import java.awt.Rectangle;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.InvalidPropertiesFormatException;
import java.util.LinkedList;
import java.util.List;
import java.util.Properties;
import java.util.function.Consumer;
import java.util.function.Supplier;

import jp.fourthline.mabiicco.midi.DLSLoader;
import jp.fourthline.mabiicco.midi.MMLMidiTrack.OverlapMode;
import jp.fourthline.mabiicco.midi.SoundEnv;
import jp.fourthline.mabiicco.ui.PianoRollScaler.MouseScrollWidth;
import jp.fourthline.mabiicco.ui.PianoRollView;
import jp.fourthline.mabiicco.ui.MMLSeqView.ScrollFollowMode;
import jp.fourthline.mabiicco.ui.TimeBox;
import jp.fourthline.mabiicco.ui.color.ColorSet;
import jp.fourthline.mabiicco.ui.color.ScaleColor;
import jp.fourthline.mabiicco.ui.editor.VelocityEditor.VelocityWidth;
import jp.fourthline.mmlTools.MMLBuilder;
import jp.fourthline.mmlTools.MMLScore;
import jp.fourthline.mmlTools.core.MMLText;
import jp.fourthline.mmlTools.core.ResourceLoader;

public final class MabiIccoProperties {
	private final PreloadedProperties properties = new PreloadedProperties();

	private static final MabiIccoProperties instance = new MabiIccoProperties();
	private final static String CONFIG_FILE = ".mabiicco.config";


	/** Recently opened file */
	private static final String RECENT_FILE = "app.recent_file";

	/** DLS file */
	private final StringProperty dls_file = new StringProperty("app.dls_file", AppResource.appText("default.dls_file"));

	/** Window maximized */
	public final Property<Boolean> windowMaximize = new BooleanProperty("window.maximize", false);

	/** Window position x coordinate */
	private static final String WINDOW_X = "window.x";

	/** Window position y coordinate */
	private static final String WINDOW_Y = "window.y";

	/** Window width */
	private static final String WINDOW_WIDTH = "window.width";

	/** Window height */
	private static final String WINDOW_HEIGHT = "window.height";

	/** Height scale of the piano roll view */
	public final EnumProperty<PianoRollView.NoteHeight> pianoRollNoteHeight = new EnumProperty<>("view.pianoRoll.heightScale", PianoRollView.NoteHeight.values(), PianoRollView.NoteHeight.H8);

	/** timeBox Index */
	public final EnumProperty<TimeBox.Type> timebox = new EnumProperty<>("view.timeBox", TimeBox.Type.values(), TimeBox.Type.MEASURE);

	/** Sound source setting index */
	public final EnumProperty<SoundEnv> soundEnv = new EnumProperty<>("function.sound_env", SoundEnv.values(), SoundEnv.MABINOGI);

	/** Enable/disable click play */
	public final Property<Boolean> enableClickPlay = new BooleanProperty("function.enable_click_play", true);

	/** Enable/disable the tempo display */
	public final Property<Boolean> enableViewTempo = new BooleanProperty("function.enable_view_tempo", true);

	/** Enable/disable the marker display */
	public final Property<Boolean> enableViewMarker = new BooleanProperty("function.enable_view_marker", true);

	/** Edit mode. When not editing, there is no active part and the MML TextPanel is hidden. */
	public final Property<Boolean> enableEdit = new BooleanProperty("function.enable_edit", true);

	/** Range boundary display */
	public final Property<Boolean> viewRange = new BooleanProperty("view.pianoRoll.range", true);

	/** Instrument attribute display */
	public final Property<Boolean> instAttr = new BooleanProperty("view.instrument.attribute", true);

	/** Show all velocities */
	public final Property<Boolean> showAllVelocity = new BooleanProperty("view.pianoRoll.show_all_velocity", false);

	/** Velocity line */
	public final Property<Boolean> viewVelocityLine = new BooleanProperty("view.velocity.line", true);

	/** Active part switching by note click */
	public final Property<Boolean> activePartSwitch = new BooleanProperty("function.active_part_switch", false);

	/** Precise MML optimization */
//	public final Property<Boolean> enableMMLPreciseOptimize = new BooleanProperty("function.mml_precise_optimize", true, (t) -> MMLStringOptimizer.setEnablePreciseOptimize(t.booleanValue()));

	/** MML optimization level */
	public final EnumProperty<MMLOptimizeLevel> mmlOptimizeLevel = new EnumProperty<>("function.mml_optimize_level", MMLOptimizeLevel.values(), MMLOptimizeLevel.LV2, t -> t.change());

	/** Midi Device */
	public final Property<String> midiInputDevice = new StringProperty("midi.input_device");

	/** Scale color */
	public final EnumProperty<ScaleColor> scaleColor = new EnumProperty<>("scale.color", ScaleColor.values(), ScaleColor.C_MAJOR);

	/** MIDI keyboard chord input */
	public final Property<Boolean> midiChordInput = new BooleanProperty("midi.chord_input", false);

	/** File history */
	public static final int MAX_FILE_HISTORY = 8;
	private static final String FILE_HISTORY = "file.history";

	/** Whether to allow tempo output to the harmony parts */
	// Removed 2024/08/05.
//	public final Property<Boolean> mmlTempoAllowChordPart = new BooleanProperty("function.mml_tempo_allow_chord_part", true, t -> MMLTrack.setTempoAllowChordPart(t.booleanValue()));

	/** Percussion motion correction */
	public final Property<Boolean> percussionMotionFix = new BooleanProperty("function.percussion_motion_fix", false);

	/** MML empty correction */
	public final Property<String> mmlEmptyCorrection = new StringProperty("function.mml_empty_correction", AppResource.appText("mml.emptyCorrection.default"), t -> MMLText.setMelodyEmptyStr(t));

	/** VZero Tempo */
	public final Property<Boolean> mmlVZeroTempo = new BooleanProperty("function.mml_vzero_tempo", false, t -> MMLBuilder.setMMLVZeroTempo(t.booleanValue()));

	/** fix64 Tempo */
	public final Property<Boolean> mmlFix64Tempo = new BooleanProperty("function.mml_fix64_tempo", false, t -> MMLScore.setMMLFix64(t.booleanValue()));

	/** LAF */
	public final EnumProperty<Laf> laf = new EnumProperty<>("ui.laf", Laf.values(), Laf.LIGHT, t -> ColorSet.update(t.isLight()));

	/** Fix the UI scale at 100% */
	public final Property<Boolean> uiscaleDisable = new BooleanProperty("ui.scale_disable", false);

	/** Overlap mode */
	/* Since the 2023/04/19 update, overlapping notes work fine, so this is now a fixed value */
	//	public final IndexProperty<OverlapMode> overlapMode = new IndexProperty<>("function.overlap_mode", OverlapMode.values(), OverlapMode.INST);
	public final Property<OverlapMode> overlapMode = new FixedProperty<>(OverlapMode.ALL);

	/** Use the built-in sound source */
	public final Property<Boolean> useDefaultSoundBank = new BooleanProperty("function.use_default_soundbank", false);

	/** Show the tick conversion dialog when deleting a tempo too */
	public final Property<Boolean> enableTempoDeleteWithConvert = new BooleanProperty("function.tempoDeleteWithConvert", false);

	/** Horizontal scroll amount for the mouse wheel */
	public final EnumProperty<MouseScrollWidth> mouseScrollWidth = new EnumProperty<>("function.mouse_scroll_width", MouseScrollWidth.values(), MouseScrollWidth.AUTO);

	/** Regenerate the MML when a file is opened (without comparing to the old data) */
	public final Property<Boolean> reGenerateWithOpen = new BooleanProperty("function.reGenerateWithOpen", true);

	/** Velocity Editor */
	public final Property<Boolean> velocityEditor = new BooleanProperty("function.velocityEditor", false);

	/** Velocity bar width */
	public final EnumProperty<VelocityWidth> velocityWidth = new EnumProperty<>("function.velocityEditor.velocity_width", VelocityWidth.values(), VelocityWidth.W4);

	/** DrumConverter: custom map */
	public final Property<String> drumConvertCustomMap = new StringProperty("function.drum_convert_custom_map");

	/** Scroll follow mode during playback */
	public final EnumProperty<ScrollFollowMode> scrollFollowMode = new EnumProperty<>("function.scroll_follow_mode", ScrollFollowMode.values(), ScrollFollowMode.NORMAL);

	public static MabiIccoProperties getInstance() {
		return instance;
	}

	private MabiIccoProperties() {
		initFileHistory();
	}

	public String getRecentFile() {
		return properties.getProperty(RECENT_FILE, "");
	}

	public void setRecentFile(String path) {
		properties.setProperty(RECENT_FILE, path);
		properties.save();
	}

	public List<File> getDlsFile() {
		return convertDLSList(dls_file.get());
	}

	public List<File> getDlsDefaultFile() {
		return convertDLSList(dls_file.getDefault());
	}

	private List<File> convertDLSList(String str) {
		String[] filenames = str.split(",", DLSLoader.DLS_LOAD_LIMIT);
		ArrayList<File> fileArray = new ArrayList<>();
		for (String filename : filenames) {
			if (filename.toLowerCase().endsWith(".dls")) {
				fileArray.add(new File(filename));
			}
		}
		return fileArray;
	}

	public void setDlsFile(List<File> fileArray) {
		if (fileArray != null) {
			StringBuilder sb = new StringBuilder();
			if (fileArray.size() > 0) {
				for (File file : fileArray) {
					sb.append(file.getPath()).append(',');
				}
				sb.deleteCharAt(sb.length()-1);
			}
			dls_file.set(sb.toString());
		}
	}

	public Rectangle getWindowRect() {
		String x = properties.getProperty(WINDOW_X, null);
		String y = properties.getProperty(WINDOW_Y, null);
		String width = properties.getProperty(WINDOW_WIDTH, null);
		String height = properties.getProperty(WINDOW_HEIGHT, null);

		if ( (x == null) || (y == null) || (width == null) || (height == null) ) {
			return null;
		}
		return new Rectangle(
				Integer.parseInt(x),
				Integer.parseInt(y),
				Integer.parseInt(width),
				Integer.parseInt(height)
				);
	}

	public void setWindowRect(Rectangle rect) {
		if (!windowMaximize.get()) {
			if ( (rect.getX() >= 0.0) && (rect.getY() >= 0.0) ) {
				properties.setProperty(WINDOW_X, Integer.toString((int)rect.getX()));
				properties.setProperty(WINDOW_Y, Integer.toString((int)rect.getY()));
				properties.setProperty(WINDOW_WIDTH, Integer.toString((int)rect.getWidth()));
				properties.setProperty(WINDOW_HEIGHT, Integer.toString((int)rect.getHeight()));
				properties.save();
			}
		}
	}

	private final LinkedList<File> fileHistory = new LinkedList<>();
	private void initFileHistory() {
		for (int i = 0; i < MAX_FILE_HISTORY; i++) {
			String s = properties.getProperty(FILE_HISTORY+i);
			if (s != null) {
				fileHistory.addLast( new File(s) );
			}
		}
	}

	public File[] getFileHistory() {
		File[] list = new File[ fileHistory.size() ];
		return fileHistory.toArray( list );
	}

	public void setFileHistory(File file) {
		fileHistory.remove(file);
		fileHistory.addFirst(file);
		while (fileHistory.size() > MAX_FILE_HISTORY) {
			fileHistory.removeLast();
		}
		for (int i = 0; i < fileHistory.size(); i++) {
			properties.setProperty(FILE_HISTORY+i, fileHistory.get(i).getAbsolutePath());
		}
		properties.save();
	}

	public interface Property<T> extends Supplier<T> {
		void set(T value);
	}

	public static class FixedProperty<T> implements Property<T> {
		private final T value;
		private FixedProperty(T v) {
			value = v;
		}

		@Override
		public void set(T value) {
			throw new AssertionError();
		}

		@Override
		public T get() {
			return value;
		}
	}

	private abstract class AbstractProperty<T> implements Property<T> {
		protected final String name;
		protected final T defaultValue;
		protected Consumer<T> optDo;

		private AbstractProperty(String name, T defaultValue, Consumer<T> optDo) {
			this.name = name;
			this.defaultValue = defaultValue;
			this.optDo = optDo;
			if (optDo != null) {
				optDo.accept(get());
			}
		}

		@Override
		public void set(T str) {
			properties.setProperty(name, stringValue(str));
			properties.save();
			if (optDo != null) {
				optDo.accept(str);
			}
		}

		@Override
		public T get() {
			String str = properties.getProperty(name, stringValue(defaultValue));
			T value = parseValue(str);
			if (value == null) {
				value = defaultValue;
			}
			return value;
		}

		public T getDefault() {
			return this.defaultValue;
		}

		abstract protected T parseValue(String str);
		abstract protected String stringValue(T v);
	}

	private final class StringProperty extends AbstractProperty<String> {
		private StringProperty(String name) {
			super(name, "", null);
		}

		private StringProperty(String name, String defaultValue) {
			super(name, defaultValue, null);
		}

		private StringProperty(String name, String defaultValue, Consumer<String> optDo) {
			super(name, defaultValue, optDo);
		}

		@Override
		protected String parseValue(String str) {
			return str;
		}

		@Override
		protected String stringValue(String v) {
			return v == null ? defaultValue : v;
		}
	}

	private final class BooleanProperty extends AbstractProperty<Boolean> {
		private BooleanProperty(String name, boolean defaultValue) {
			super(name, defaultValue, null);
		}

		private BooleanProperty(String name, boolean defaultValue, Consumer<Boolean> optDo) {
			super(name, defaultValue, optDo);
		}

		@Override
		protected Boolean parseValue(String str) {
			return Boolean.parseBoolean(str);
		}

		@Override
		protected String stringValue(Boolean v) {
			return Boolean.toString(v);
		}
	}

	public final class EnumProperty<T extends Enum<T>> extends AbstractProperty<T> {
		private final T[] values;

		private EnumProperty(String name, T[] values, T defaultValue) {
			this(name, values, defaultValue, null);
		}

		private EnumProperty(String name, T[] values, T defaultValue, Consumer<T> optDo) {
			super(name, defaultValue, null); // values isn't assigned yet, so don't run optDo.
			this.values = values;
			this.optDo = optDo;
			if (optDo != null) {
				optDo.accept(get());
			}
		}

		@Override
		protected T parseValue(String str) {
			for (T t : values) {
				if (stringValue(t).equals(str)) {
					return t;
				}
			}
			try {
				int index = Integer.parseInt(str);
				if ((index >= 0) && (index < values.length)) {
					var t = values[index];
					set(t);
					return t;
				}
			} catch (NumberFormatException e2) {}
			return defaultValue;
		}

		@Override
		protected String stringValue(T v) {
			return v.name();
		}

		public T[] getValues() {
			return values;
		}

		public T getDefault() {
			return defaultValue;
		}
	}

	private static final class PreloadedProperties extends Properties {
		private static final long serialVersionUID = 7450043736414817020L;
		private final boolean test_mode;
		private final String path;
		private PreloadedProperties() {
			test_mode = System.getProperty("mabiicco.test_mode") != null;
			path = ResourceLoader.getAppConfigPath(CONFIG_FILE);
			if (!test_mode) {
				try (FileInputStream in = new FileInputStream(path)) {
					super.load(in);
				} catch (InvalidPropertiesFormatException e) {
				} catch (FileNotFoundException e) {
				} catch (IOException e) {
					e.printStackTrace();
				}
			}
		}

		private void save() {
			if (!test_mode) {
				try (FileOutputStream out = new FileOutputStream(path)) {
					store(out, "");
				} catch (FileNotFoundException e) {
					e.printStackTrace();
				} catch (IOException e) {
					e.printStackTrace();
				}
			}
		}
	}
}
