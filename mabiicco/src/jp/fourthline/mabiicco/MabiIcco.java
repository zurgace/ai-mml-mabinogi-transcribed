/*
 * Copyright (C) 2014-2025 たんらる
 */

package jp.fourthline.mabiicco;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.PrintStream;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.function.BooleanSupplier;

import javax.sound.midi.InvalidMidiDataException;
import javax.swing.JOptionPane;

import jp.fourthline.mabiicco.midi.InstType;
import jp.fourthline.mabiicco.midi.MabiDLS;
import jp.fourthline.mabiicco.ui.DLSSetupDialog;
import jp.fourthline.mabiicco.ui.MainFrame;
import jp.fourthline.mmlTools.MMLTrack;
import jp.fourthline.mmlTools.core.MMLException;
import jp.fourthline.mmlTools.core.MMLTickTable;
import jp.fourthline.mmlTools.core.NanoTime;
import jp.fourthline.mmlTools.parser.MidiFile;

import static jp.fourthline.mabiicco.AppResource.appText;

/**
 * MabiIcco application class (Main).
 * 
 * MML processing uses MMLTools; loading the DLS and playing sound uses MIDI.
 * <pre>
 * 1. Initialize MIDI.
 * 2. Load the instrument info from the DLS files. (The waves are not loaded)
 * 3. If there are no DLS files, show a file selection dialog.
 * </pre>
 */
public final class MabiIcco {
	public interface ISplash {
		void setVisible(boolean b);
		void updateProgress(String s, int v);
		void dispose();
	}
	private final String[] args;
	private final ISplash splash;

	private final MabiIccoProperties appProperties;
	private final MabiDLS dls;

	public MabiIcco(String[] args) {
		splash = (System.getProperty("mabiicco.splash") == null) ? new Splash() : new Splash2(); 
		this.args = args;
		splash.setVisible(true);
		appProperties = MabiIccoProperties.getInstance();
		dls = MabiDLS.getInstance();
	}

	public void start() throws Exception {
		splash.updateProgress(appText("init.midi"), 10);
		initialize();
	}

	private boolean tempoAllowChordPart(int t) {
		var inst = dls.getInstByProgram(t);
		if (inst != null) {
			return inst.getType().allowTempoChordPart();
		}
		return true;
	}

	public boolean percussionMotionFix(int t) {
		if (appProperties.percussionMotionFix.get()) {
			var inst = dls.getInstByProgram(t);
			var type = inst.getType();
			return ( (type == InstType.KPUR) || (type == InstType.PERCUSSION) );
		}
		return false;
	}

	private void initialize() throws Exception {
		// Run in parallel
		CompletableFuture.runAsync(() -> MMLTickTable.getInstance());
		ActionDispatcher dispatcher = ActionDispatcher.getInstance();

		// initialize
		dls.initializeMIDI();
		splash.updateProgress("OK\n", 20);

		MMLTrack.setTempoAllowChordPartFunction(this::tempoAllowChordPart);
		MMLTrack.setPercussionMotionFixFunction(this::percussionMotionFix);

		if (appProperties.useDefaultSoundBank.get()) {
			dls.loadingDefaultSound();
		} else {
			loadingDLS();
		}

		if (!appProperties.useDefaultSoundBank.get()) {
			// When not using the built-in sound source, enable program conversion when reading MIDI files
			MidiFile.enableInstPatch();
		}

		// Tick table verify
		if (!MMLTickTable.getInstance().verify()) {
			throw new IllegalTickTableException();
		}

		// create MainFrame
		MainFrame mainFrame = new MainFrame(dispatcher, dispatcher);
		mainFrame.setTransferHandler(new FileTransferHandler(dispatcher));
		splash.updateProgress("", 100);
		dispatcher.setMainFrame(mainFrame).initialize();
		if (dispatcher.recoveryCheck()) {
		} else if (args.length > 0) {
			startOpen(dispatcher, args[0]);
		}
		mainFrame.setVisible(true);
		splash.dispose();

		dls.getWavout().startDataLine();
	}

	private void startOpen(ActionDispatcher dispatcher, String s) {
		File f = new File(s);
		// Upstream falls back to a LauncherSupport class (Windows exe launcher) that is not in the public source.
		if (f.exists()) {
			dispatcher.checkAndOpenMMLFile(f);
		}
	}

	private void loadingDLS() {
		// loading DLS
		splash.updateProgress(appText("init.dls"), 20);
		BooleanSupplier doLoadDLS = () -> {
			try {
				return tryloadDLSFiles(20, 80);
			} catch (IOException e) {
				e.printStackTrace();
			}
			return false;
		};

		boolean st = doLoadDLS.getAsBoolean();
		while (!st) {
			if (st == false) {
				// Failed to load the DLS
				Object args[] = { appText("start.selectDLS"), appText("start.useInternal"), appText("start.exit") };
				var ret = JOptionPane.showOptionDialog(null, appText("start.message"), appText("start.title"), JOptionPane.DEFAULT_OPTION, JOptionPane.QUESTION_MESSAGE, null, args, args[0]);
				if (ret == 0) {
					if (new DLSSetupDialog(null).showDialog()) {
						// If a DLS was selected, load again
						st = doLoadDLS.getAsBoolean();
					}
				} else if (ret == 1) {
					// Switch to built-in sound source mode
					appProperties.useDefaultSoundBank.set(true);
					dls.loadingDefaultSound();
					st = true;
				} else if (ret == 2) {
					// Exit
					System.exit(0);
				}
			}
		}
		splash.updateProgress("OK\n", 90);
	}

	/**
	 * Tries to load the DLS files.
	 * @return true if at least one instrument was loaded.
	 * @throws InvalidMidiDataException
	 * @throws IOException
	 */
	private boolean tryloadDLSFiles(double initialProgress, double endProgress) throws IOException {
		List<File> dlsFiles = appProperties.getDlsFile();
		if (dlsFiles.size() > 0) {
			double progressStep = (endProgress - initialProgress);
			var actList = dls.loadingDLSFiles(dlsFiles, t -> {
				var newV = progressStep * t + initialProgress;
				splash.updateProgress("", (int)newV);
			});
			if (!dlsFiles.equals(actList)) {
				System.out.println("Update DLS file list:");
				System.out.println(" > " + dlsFiles);
				System.out.println(" > " + actList);
				appProperties.setDlsFile(actList);
			}
		}

		return dls.getAvailableInstByInstType(InstType.MAIN_INST_LIST).length > 0;
	}

	public static void main(String[] args) {
		try {
			NanoTime time = NanoTime.start();
			var properties = MabiIccoProperties.getInstance();
			if (properties.uiscaleDisable.get()) {
				System.setProperty("sun.java2d.uiScale.enabled", "false");
			}

			properties.laf.get().update();

			// Set up localization of MML errors.
			MMLException.setLocalizeFunc(t -> appText(t));

			new MabiIcco(args).start();
			System.out.println("started " + time.ms() + "ms");
		} catch (Throwable e) {
			e.printStackTrace();
			try {
				e.printStackTrace(new PrintStream(AppResource.getErrFile()));
			} catch (FileNotFoundException e1) {}
			JOptionPane.showMessageDialog(null, e.getMessage(), "ERROR", JOptionPane.ERROR_MESSAGE);
			System.exit(0);
		}
	}
}
