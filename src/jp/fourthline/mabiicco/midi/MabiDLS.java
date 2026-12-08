/*
 * Copyright (C) 2013-2025 たんらる
 */

package jp.fourthline.mabiicco.midi;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.DoubleConsumer;

import javax.sound.midi.*;
import javax.sound.sampled.LineUnavailableException;

import com.sun.media.sound.SoftSynthesizer;

import jp.fourthline.mabiicco.AppErrorHandler;
import jp.fourthline.mabiicco.MabiIccoProperties;
import jp.fourthline.mmlTools.MMLEventList;
import jp.fourthline.mmlTools.MMLNoteEvent;
import jp.fourthline.mmlTools.MMLScore;
import jp.fourthline.mmlTools.MMLTempoEvent;
import jp.fourthline.mmlTools.MMLTrack;
import jp.fourthline.mmlTools.Marker;
import jp.fourthline.mmlTools.core.MMLTickTable;

/**
 * Handles MIDI using Mabinogi's DLS files.
 */
public final class MabiDLS {
	private static MabiDLS instance = null;
	private Synthesizer synthesizer;
	private Sequencer sequencer;
	private MidiChannel[] channel;
	private int[] midiChannelProgram;
	private final List<MMLNoteEvent[]> playNoteList = new ArrayList<>();
	private final List<int[]> playMidiNoteList = new ArrayList<>();
	public static final int MAX_CHANNEL_PLAY_NOTE = 4;
	private static final int CHORUS_INDEX = 3;
	private static final int NUM_CHANNEL_ON_TRACK = 4;
	private static final int MAX_MIDI_PART = MMLScore.MAX_TRACK * NUM_CHANNEL_ON_TRACK;
	private final List<InstClass> insts = new ArrayList<>();
	private final Map<File, List<InstClass>> instsMap = new LinkedHashMap<>();
	public static final int DLS_BANK = (0x79 << 7);
	public static final int DRUM_BANK = (0x78 << 7);

	public static final String[] DEFALUT_DLS_PATH = {
			"Nexon/Mabinogi/mp3/MSXspirit01.dls",
			"Nexon/Mabinogi/mp3/MSXspirit02.dls",
			"Nexon/Mabinogi/mp3/MSXspirit03.dls",
			"Nexon/Mabinogi/mp3/MSXspirit04.dls"
	};

	private final ArrayList<Runnable> notifier = new ArrayList<>();
	private final boolean[] muteState = new boolean[ MMLScore.MAX_TRACK ];
	private WavoutDataLine wavout;
	private boolean allLoaded = false;

	public static MabiDLS getInstance() {
		if (instance == null) {
			instance = new MabiDLS();
		}
		return instance;
	}

	private MabiDLS() {}

	/**
	 * initialize
	 */
	public void initializeMIDI() throws MidiUnavailableException, InvalidMidiDataException, IOException, LineUnavailableException {
		this.synthesizer = MidiSystem.getSynthesizer();
		HashMap<String, Object> info = new HashMap<>();
		info.put("midi channels", MAX_MIDI_PART);
		info.put("large mode", "true");
		//		info.put("load default soundbank", "false");
		info.put("max polyphony", "256");
		((SoftSynthesizer)this.synthesizer).open(wavout = new WavoutDataLine(), info);
		addTrackEndNotifier(() -> wavout.stopRec());

		long latency = this.synthesizer.getLatency();
		int maxPolyphony = this.synthesizer.getMaxPolyphony();
		int midiChannels = this.synthesizer.getChannels().length;
		System.out.printf("Latency: %d\nMaxPolyphony: %d\nChannels: %d\n", latency, maxPolyphony, midiChannels);

		this.sequencer = MidiSystem.getSequencer(false);
		this.sequencer.open();
		this.sequencer.addMetaEventListener(meta -> {
			int type = meta.getType();
			if (type == MMLTempoEvent.META) {
				// Handle tempo events.
				byte[] metaData = meta.getData();
				sequencer.setTempoInMPQ(ByteBuffer.wrap(metaData).getInt());
			} else if (type == 0x2f) {
				// End of track; don't loop when writing WAV.
				if (loop && !wavout.isRec()) {
					sequenceStart();
				} else {
					notifier.forEach(t -> t.run());
				}
			}
		});

		// Initialize the sequencer and synthesizer
		initializeSynthesizer();
		Transmitter transmitter = this.sequencer.getTransmitter();
		transmitter.setReceiver(new ExtendMessage.ExtendReceiver(this.synthesizer.getReceiver(), MAX_MIDI_PART));
	}

	// Parameters also used for loop playback.
	private boolean loop = false;
	private long startTick;
	private int startTempo;

	public void setLoop(boolean b) {
		this.loop = b;
	}

	public boolean isLoop() {
		return this.loop;
	}

	/**
	 * Converts the MMLScore to a MIDI sequence and starts playback.
	 * @param mmlScore
	 * @param startTick
	 */
	public void createSequenceAndStart(MMLScore mmlScore, long startTick) {
		createSequenceAndStandby(mmlScore, startTick);
		sequenceStart();
	}

	/**
	 * Converts the MMLScore to a MIDI sequence and prepares playback.
	 * @param mmlScore
	 * @param startTick
	 */
	private void createSequenceAndStandby(MMLScore mmlScore, long startTick) {
		try {
			MabiDLS.getInstance().loadRequiredInstruments(mmlScore);
			Sequencer sequencer = MabiDLS.getInstance().getSequencer();
			Sequence sequence = createSequenceOnSepChannel(mmlScore);
			sequencer.setSequence(sequence);
			this.startTick = startTick;
			this.startTempo = mmlScore.getTempoOnTick(startTick);
			updateMidiControl(mmlScore);
		} catch (InvalidMidiDataException e) {
			e.printStackTrace();
		}
	}

	public IWavoutState getWavout() {
		return wavout;
	}

	public void startWavout(MMLScore mmlScore, File outFile, Runnable endNotify, int bufSizeHint) throws IOException {
		createSequenceAndStandby(mmlScore, 0);
		wavout.startRec(outFile, endNotify, bufSizeHint);
		sequenceStart();
	}

	public void stopWavout() {
		wavout.stopRec();
		sequencer.stop();
	}

	public void allNoteOff() {
		for (MidiChannel ch : this.channel) {
			ch.allNotesOff();

			// sustain off
			ch.controlChange(64, 0);
			ch.resetAllControllers();
		}
	}

	private void sequenceStart() {
		allNoteOff();
		midiSetMuteState();
		sequencer.setTickPosition(startTick);
		sequencer.setTempoInBPM(startTempo);
		sequencer.start();
	}

	public void addTrackEndNotifier(Runnable n) {
		notifier.add(n);
	}

	public void loadingDefaultSound() {
		try {
			boolean nameConvert = MabiIccoProperties.getInstance().soundEnv.get().nameConvertForDefaultSoundBank();
			List<InstClass> loadList = InstClass.defaultSoundBank(nameConvert);
			for (InstClass inst : loadList) {
				if (!insts.contains(inst)) {
					insts.add(inst);
				}
			}
		} catch (MidiUnavailableException e) {
			e.printStackTrace();
		}

		for (var inst : insts) {
			this.synthesizer.loadInstrument(inst.getInstrument());
		}
		allLoaded = true;
	}

	public List<File> loadingDLSFiles(List<File> fileList, DoubleConsumer progress) throws IOException {
		var loader = new DLSLoader(fileList);
		return loader.load(progress, insts, instsMap);
	}

	public Map<File, List<InstClass>> getInstsMap() {
		return this.instsMap;
	}

	public synchronized void loadRequiredInstruments(MMLScore score) {
		if (allLoaded) {
			return;
		}

		List<InstClass> requiredInsts = new ArrayList<>();
		List<MMLTrack> trackList = new ArrayList<>(score.getTrackList());
		for (MMLTrack track : trackList) {
			InstClass inst1 = getInstByProgram( track.getProgram() );
			InstClass inst2 = getInstByProgram( track.getSongProgram() );
			if ( (inst1 != null) && (!requiredInsts.contains(inst1)) ) {
				requiredInsts.add(inst1);
			}
			if ( (inst2 != null) && (!requiredInsts.contains(inst2)) ) {
				requiredInsts.add(inst2);
			}
		}

		loadRequiredInstruments(requiredInsts);
	}

	public synchronized void loadRequiredInstruments(List<InstClass> requiredInsts) {
		// load required Instruments
		List<Instrument> loadedList = Arrays.asList(synthesizer.getLoadedInstruments());
		for (InstClass inst : requiredInsts) {
			try {
				Instrument instrument = inst.getInstrument();
				if (!loadedList.contains(instrument)) {
					synthesizer.loadInstrument(instrument);
				}
			} catch (OutOfMemoryError e) {
				AppErrorHandler.getInstance().exec();
				System.exit(1);
			}
		}
	}

	public Sequencer getSequencer() {
		return sequencer;
	}

	public Synthesizer getSynthesizer() {
		return synthesizer;
	}

	private void initializeSynthesizer() throws InvalidMidiDataException, IOException, MidiUnavailableException {
		this.channel = this.synthesizer.getChannels();
		this.midiChannelProgram = new int[ this.channel.length ];
		for (int i = 0; i < this.channel.length; i++) {
			this.playNoteList.add(new MMLNoteEvent[MAX_CHANNEL_PLAY_NOTE]);
			this.playMidiNoteList.add(new int[MAX_CHANNEL_PLAY_NOTE]);
		}

		for (MidiChannel ch : this.channel) {
			ch.programChange(DLS_BANK, 0);

			/* ctrl 91 general-purpose effect 1 (reverb) */
			ch.controlChange(91, 0);

			// sustain off
			ch.controlChange(64, 0);
		}

		// Unload everything but the drums from the default SoundBank.
		var sb = this.synthesizer.getDefaultSoundbank();
		var list = new ArrayList<Patch>();
		for (var inst : sb.getInstruments()) {
			var p = inst.getPatch();
			if (p instanceof com.sun.media.sound.ModelPatch patch) {
				if (!patch.isPercussion()) {
					list.add(patch);
				}
			}
		}
		this.synthesizer.unloadInstruments(sb, list.toArray(Patch[]::new));

		all();
	}

	public List<InstClass> getAllInst() {
		return insts;
	}

	public InstClass[] getAvailableInstByInstType(List<InstType> e) {
		return insts.stream()
				.filter(inst -> e.contains(inst.getType()))
				.toArray(size -> new InstClass[size]);
	}

	public InstClass getInstByProgram(int program) {
		for (InstClass inst : insts) {
			if (inst.getProgram() == program) {
				return inst;
			}
		}

		// Compare with the bank info removed
		for (InstClass inst : insts) {
			if (InstClass.toMidiProram(inst.getProgram()) == InstClass.toMidiProram(program)) {
				return inst;
			}
		}

		return null;
	}

	/**
	 * Gets the channel number from the track index and part index.
	 * @param trackIndex
	 * @param partIndex
	 * @return
	 */
	private int getChannel(int trackIndex, int partIndex) {
		return trackIndex * NUM_CHANNEL_ON_TRACK + partIndex;
	}

	/**
	 * Plays a single note
	 */
	public void playNote(MMLScore score, int note, int velocity, int trackIndex, int partIndex) {
		int channel = getChannel(trackIndex, partIndex);
		MMLNoteEvent playNote = this.playNoteList.get(channel)[0];
		if ( (playNote == null) || (playNote.getNote() != note) ) {
			playNote = new MMLNoteEvent(note, 0, 0, velocity);
		}
		playNotes(score, new MMLNoteEvent[] { playNote }, trackIndex, partIndex);
	}

	public void playDrum(boolean isMidi, int note, int velocity, int program) {
		int channel = 9;
		int bank = 0;
		if (isMidi) {
			program = 0;
		} else {
			bank = DLS_BANK;
		}
		MidiChannel midiChannel = this.channel[channel];
		midiChannel.setMute(false);
		midiChannel.controlChange(10, 64);
		midiChannel.controlChange(7, 100);
		midiChannel.programChange(bank, program);
		if (note >= 0) {
			midiChannel.noteOn(isMidi ? note : getInstByProgram(program).convertNoteMML2Midi(note), velocity);
		} else {
			midiChannel.allNotesOff();
		}
	}

	/** Plays a chord */
	public void playNotes(MMLScore score, MMLNoteEvent[] noteList, int trackIndex, int partIndex) {
		int channel = getChannel(trackIndex, partIndex);

		/* Don't play while the sequencer is playing */
		if (sequencer.isRunning()) {
			return;
		}
		if (channel >= this.channel.length) {
			return;
		}
		updateMidiControl(score);

		// Temporarily unmute the channel without changing the mute setting
		this.channel[channel].setMute(false); // TODO: with mute & channels such as electric guitar/cello/violin, a residual sound lingers.

		setTrackPanpot(trackIndex, 64);
		setTrackVolume(trackIndex, MMLTrack.INITIAL_VOLUME);
		MMLNoteEvent[] playNoteEvents = this.playNoteList.get(channel);
		int[] playMidiNote = this.playMidiNoteList.get(channel);
		MidiChannel midiChannel = this.channel[channel];
		int program = midiChannelProgram[channel];
		var instClass = getInstByProgram(program);

		for (int i = 0; i < playNoteEvents.length; i++) {
			MMLNoteEvent note = null;
			if ( (noteList != null) && (i < noteList.length) ) {
				note = noteList[i];
			}
			if ( (note == null) || (!note.equals(playNoteEvents[i])) ) {
				if (playNoteEvents[i] != null) {
					midiChannel.noteOff( playMidiNote[i] );
					playNoteEvents[i] = null;
				}
			}
			if ( (note != null) && (!note.equals(playNoteEvents[i]))) {
				int velocity = convertVelocityOnAtt(instClass, note.getNote(), note.getVelocity());
				int midiNote = instClass.convertNoteMML2Midi(note.getNote());
				if (midiNote >= 0) {
					midiChannel.noteOn(midiNote, velocity);
				}
				playNoteEvents[i] = note;
				playMidiNote[i] = midiNote;
			}
		}
	}

	/**
	 * Selects the program number for the song part
	 * @param program
	 * @param songProgram
	 * @return
	 */
	public int selectSongProgram(int program, int songProgram) {
		int ret = program;
		if ((getInstByProgram(program).getType() != InstType.VOICE) && (songProgram >= 0)) {
			ret = songProgram;
		}
		return ret;
	}

	private void changeProgram(int trackIndex, int program, int songProgram) {
		int midiProgram = InstClass.toMidiProram(program);
		int bank = InstClass.toMidiBank(program);
		bank += DLS_BANK;

		if ((program & InstClass.DRUM) != 0) {
			bank = DRUM_BANK;
			program -= InstClass.DRUM;
		}
		int chorusChannel = getChannel(trackIndex, CHORUS_INDEX);
		for (int i = getChannel(trackIndex, 0); i < chorusChannel; i++) {
			channel[i].programChange(bank, midiProgram);
			midiChannelProgram[i] = program;
		}

		channel[chorusChannel].programChange(DLS_BANK, selectSongProgram(program, songProgram));
	}

	/**
	 * Sets the panpot of the given track.
	 * @param trackIndex
	 * @param panpot
	 */
	public void setTrackPanpot(int trackIndex, int panpot) {
		if ( (trackIndex < 0) || (trackIndex >= MMLScore.MAX_TRACK) ) {
			throw new IllegalArgumentException("trackIndex: " + trackIndex);
		}

		for (int i = getChannel(trackIndex, 0); i < getChannel(trackIndex+1, 0); i++) {
			channel[i].controlChange(10, panpot);
		}
	}

	/**
	 * Sets the main volume of the given track.
	 * @param trackIndex
	 * @param volume
	 */
	public void setTrackVolume(int trackIndex, int volume) {
		if ( (trackIndex < 0) || (trackIndex >= MMLScore.MAX_TRACK) ) {
			throw new IllegalArgumentException("trackIndex: " + trackIndex);
		}

		for (int i = getChannel(trackIndex, 0); i < getChannel(trackIndex+1, 0); i++) {
			channel[i].controlChange(7, volume);
		}
	}

	public void toggleMute(int trackIndex) {
		if ( (trackIndex < 0) || (trackIndex >= MMLScore.MAX_TRACK) ) {
			throw new IllegalArgumentException("trackIndex: " + trackIndex);
		}

		muteState[trackIndex] = !muteState[trackIndex];
		midiSetMuteState();
	}

	public void setMute(int trackIndex, boolean mute) {
		if ( (trackIndex < 0) || (trackIndex >= MMLScore.MAX_TRACK) ) {
			throw new IllegalArgumentException("trackIndex: " + trackIndex);
		}

		muteState[trackIndex] = mute;
		midiSetMuteState();
	}

	public boolean getMute(int trackIndex) {
		if ( (trackIndex < 0) || (trackIndex >= MMLScore.MAX_TRACK) ) {
			throw new IllegalArgumentException("trackIndex: " + trackIndex);
		}
		return muteState[trackIndex];
	}

	public void solo(int trackIndex) {
		if ( (trackIndex < 0) || (trackIndex >= MMLScore.MAX_TRACK) ) {
			throw new IllegalArgumentException("trackIndex: " + trackIndex);
		}

		for (int i = 0; i < muteState.length; i++) {
			muteState[i] = (i != trackIndex);
		}
		midiSetMuteState();
	}

	public void all() {
		for (int i = 0; i < muteState.length; i++) {
			muteState[i] = false;
		}
		midiSetMuteState();
	}

	/** Applies the MuteState to MIDI. */
	private void midiSetMuteState() {
		for (int i = 0; i < muteState.length; i++) {
			for (int chIndex = getChannel(i, 0); chIndex < getChannel(i+1, 0); chIndex++) {
				channel[chIndex].setMute(muteState[i]);
			}
		}
	}

	public void updateMidiControl(MMLScore score) {
		int trackCount = 0;
		for (MMLTrack mmlTrack : score.getTrackList()) {
			this.setTrackPanpot(trackCount, mmlTrack.getPanpot());
			this.setTrackVolume(trackCount, mmlTrack.getVolume());
			this.changeProgram(trackCount, mmlTrack.getProgram(), mmlTrack.getSongProgram());
			trackCount++;
		}
	}

	/**
	 * Creates a MIDI sequence.
	 * Can't be used since the channel layout was changed.
	 * @throws InvalidMidiDataException 
	 */
	public Sequence createSequenceForPlay(MMLScore score) throws InvalidMidiDataException {
		return createSequence(score, 1, true, false, true);
	}

	/**
	 * Creates a MIDI sequence.
	 * @throws InvalidMidiDataException 
	 */
	public Sequence createSequenceForMidi(MMLScore score) throws InvalidMidiDataException {
		return createSequence(score, 0, false, true, false);
	}

	/**
	 * Creates a MIDI sequence.
	 * @param score
	 * @param startOffset
	 * @param attackDelayCorrect
	 * @param withMeta
	 * @return
	 * @throws InvalidMidiDataException
	 */
	private Sequence createSequence(MMLScore score, int startOffset, boolean attackDelayCorrect, boolean withMeta, boolean withMute) throws InvalidMidiDataException {
		Sequence sequence = new Sequence(Sequence.PPQ, MMLTickTable.TPQN);
		int totalTick = score.getTotalTickLength();
		Track track = sequence.createTrack();

		// Markers
		if (withMeta) {
			for (Marker marker : score.getMarkerList()) {
				var data = marker.getMetaData();
				track.add(new MidiEvent(new MetaMessage(Marker.META, data, data.length), marker.getTickOffset()));
			}
		}

		// Global tempo
		List<MMLTempoEvent> globalTempoList = score.getTempoEventList();
		for (MMLTempoEvent tempoEvent : globalTempoList) {
			byte[] tempo = tempoEvent.getMetaData();
			int tickOffset = tempoEvent.getTickOffset();
			if (tickOffset >= totalTick) {
				break;
			}
			track.add(new MidiEvent(new MetaMessage(MMLTempoEvent.META, tempo, tempo.length), tickOffset));
		}

		int trackCount = 0;
		for (MMLTrack mmlTrack : score.getTrackList()) {
			convertMidiTrack(sequence.createTrack(), mmlTrack, trackCount, mmlTrack.getProgram(), startOffset, attackDelayCorrect, withMeta, withMute);
			if (mmlTrack.getSongProgram() >= 0) {
				convertMidiTrack(sequence.createTrack(), mmlTrack, trackCount+MMLScore.MAX_TRACK, mmlTrack.getSongProgram(), startOffset, attackDelayCorrect, withMeta, withMute);
			}
			trackCount++;
			if (trackCount >= this.channel.length) {
				break;
			}
		}

		return sequence;
	}

	/**
	 * Creates a sequence that plays every part on its own channel
	 * @param score
	 * @return
	 * @throws InvalidMidiDataException
	 */
	public Sequence createSequenceOnSepChannel(MMLScore score) throws InvalidMidiDataException {
		Sequence sequence = new Sequence(Sequence.PPQ, MMLTickTable.TPQN);
		int totalTick = score.getTotalTickLength();
		Track track = sequence.createTrack();

		// Global tempo
		List<MMLTempoEvent> globalTempoList = score.getTempoEventList();
		for (MMLTempoEvent tempoEvent : globalTempoList) {
			byte[] tempo = tempoEvent.getMetaData();
			int tickOffset = tempoEvent.getTickOffset();
			if (tickOffset >= totalTick) {
				break;
			}
			track.add(new MidiEvent(new MetaMessage(MMLTempoEvent.META, tempo, tempo.length), tickOffset));
		}

		int trackIndex = 0;
		for (MMLTrack mmlTrack : score.getTrackList()) {
			for (int i = 0; i < NUM_CHANNEL_ON_TRACK; i++) {
				int program = mmlTrack.getProgram();
				if ((i == CHORUS_INDEX) && (mmlTrack.getSongProgram() >= 0)) {
					program = mmlTrack.getSongProgram();
				}
				boolean[] enablePart = InstClass.getEnablePartByProgram(program);
				if (enablePart[i]) {
					var eventList = mmlTrack.getMMLEventAtIndex(i).getMMLNoteEventList();
					if (eventList.size() > 0) {
						int channel = getChannel(trackIndex, i);
						var instClass = getInstByProgram(program);
						MMLMidiTrack midiTrack = new MMLMidiTrack(instClass);
						midiTrack.setAttackDelayCorrect(mmlTrack.getAttackDelayCorrect(i));
						midiTrack.add(eventList);
						convertMidiPart(sequence.createTrack(), midiTrack.getNoteEventList(), channel, instClass, 1, true);
					}
				}
			}
			trackIndex++;
		}

		return sequence;
	}

	/**
	 * Converts all MMLEventLists in a track into one MIDI track.
	 * @param track
	 * @param channel
	 * @throws InvalidMidiDataException
	 */
	private void convertMidiTrack(Track track, MMLTrack mmlTrack, int channel, int targetProgram, int startOffset, boolean attackDelayCorrect, boolean withMeta, boolean withMute) throws InvalidMidiDataException {
		// Track name
		if (withMeta) {
			var nameData = mmlTrack.getTrackName().getBytes();
			MetaMessage nameMessage = new MetaMessage(3, nameData, nameData.length);
			track.add(new MidiEvent(nameMessage, 0));
		}

		boolean[] enablePart = InstClass.getEnablePartByProgram(targetProgram);
		InstClass instClass = getInstByProgram(targetProgram);
		MMLMidiTrack midiTrack = new MMLMidiTrack(instClass);
		for (int i = 0; i < enablePart.length; i++) {
			if (enablePart[i]) {
				if (attackDelayCorrect) {
					midiTrack.setAttackDelayCorrect(mmlTrack.getAttackDelayCorrect(i));
				}
				MMLEventList eventList = mmlTrack.getMMLEventAtIndex(i);
				midiTrack.add(eventList.getMMLNoteEventList());
			}
		}
		convertMidiPart(track, midiTrack.getNoteEventList(), channel, instClass, startOffset, withMute);
	}

	private void convertMidiPart(Track track, List<MMLNoteEvent> eventList, int channel, InstClass inst, int startOffset, boolean withMute) throws InvalidMidiDataException {
		int velocity = MMLNoteEvent.INIT_VOL;
		int targetProgram = inst.getProgram();

		// Program Change
		ShortMessage pcMessage = new ExtendMessage(ShortMessage.PROGRAM_CHANGE, 
				channel,
				targetProgram & 0xff,
				0);
		track.add(new MidiEvent(pcMessage, 0));

		// Convert note events
		for ( MMLNoteEvent noteEvent : eventList ) {
			if (withMute && noteEvent.isMute()) {
				continue;
			}
			int note = noteEvent.getNote();
			int tick = noteEvent.getTick();
			int tickOffset = noteEvent.getTickOffset() + startOffset;
			int endTickOffset = tickOffset + tick - startOffset;

			// Volume change
			if (noteEvent.getVelocity() >= 0) {
				velocity = convertVelocityOnAtt(inst, note, noteEvent.getVelocity());
			}

			try {
				int midiNote = inst.convertNoteMML2Midi(note);
				// Create the ON event
				MidiMessage message1 = new ExtendMessage(ShortMessage.NOTE_ON, 
						channel,
						midiNote,
						velocity);
				track.add(new MidiEvent(message1, tickOffset));

				// Create the OFF event
				MidiMessage message2 = new ExtendMessage(ShortMessage.NOTE_OFF,
						channel, 
						midiNote,
						0);
				track.add(new MidiEvent(message2, endTickOffset));
			} catch (InvalidMidiDataException e) {
				e.printStackTrace();
			}
		}
	}

	/**
	 * Applies the instrument's attenuation to the velocity.
	 * @param inst  instrument
	 * @param note  note before conversion
	 * @param velocity  velocity before conversion
	 * @return  velocity after conversion
	 */
	private int convertVelocityOnAtt(InstClass inst, int note, int velocity) {
		velocity = inst.getType().convertVelocityMML2Midi(velocity);
		if (velocity == 0) {
			return 0;
		}

		double attenuation = inst.getAttention(note);
		velocity = (int) Math.sqrt( Math.pow(10.0, attenuation/20) * (double)(velocity * velocity) );

		return velocity;
	}

	public List<MidiDevice.Info> getMidiInDevice() {
		ArrayList<MidiDevice.Info> midiDeviceList = new ArrayList<>();
		for (MidiDevice.Info info : MidiSystem.getMidiDeviceInfo()) {
			try {
				MidiDevice device = MidiSystem.getMidiDevice(info);
				if ( (device.getMaxTransmitters() != 0) && (device.getMaxReceivers() == 0) ) {
					// -1 means no limit.
					midiDeviceList.add(device.getDeviceInfo());
				}
			} catch (MidiUnavailableException e) {
				e.printStackTrace();
			}
		}
		return midiDeviceList;
	}

	public static void main(String[] args) {
		try {
			InstClass.debug = true;
			MabiDLS midi = new MabiDLS();
			midi.initializeMIDI();
			for (MidiDevice.Info info : MidiSystem.getMidiDeviceInfo()) {
				System.out.println(info);
			}
			var fileList = new ArrayList<File>();
//			for (String t : DEFALUT_DLS_PATH) {
			for (var file : MabiIccoProperties.getInstance().getDlsFile()) {
				fileList.add(file);
			}
			DLSLoader.noParallel = true;
			midi.loadingDLSFiles(fileList, null);
			System.exit(0);
		} catch (Exception e) {
			e.printStackTrace();
		}
	}
}
