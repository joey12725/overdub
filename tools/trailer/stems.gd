extends SceneTree
## Renders one cassette's music as a stem with the game's own synthesiser, for the trailer's score.
## Run under --write-movie so the sound is rendered offline:
##
##   godot --path . --fixed-fps 60 --write-movie <stem.avi> -s res://tools/trailer/stems.gd -- \
##         <level id> <tape 0..3> <tape speed> <beats at 120 bpm> [transpose]
##
## Prints `mark <first movie frame>` where beat zero is.

const BPM := 120.0

var _clock := 0.0


func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	var level := ContentData.load_level(a[0])
	level.music.root += int(a[4]) if a.size() > 4 else 0
	var audio := (load(Facades.AUDIO_SCENE) as PackedScene).instantiate() as AudioBase
	audio.set("time_source", func() -> float: return _clock)
	root.add_child(audio)
	await process_frame
	audio.set_mode(AudioBase.MODE_CINEMATIC)
	audio.set_volumes(1.0, 1.0, 0.0)
	audio.load_level(level)
	var tracks: Array[TrackAudioState] = []
	for i: int in OD.TAPE_COUNT:
		tracks.append(TrackAudioState.make(i == int(a[1]), float(a[2]), OD.LifeState.ALIVE, true, 1))
	audio.set_tracks(tracks)
	RenderingServer.render_loop_enabled = false
	print("mark %d" % Engine.get_process_frames())
	var n := int(float(a[3]) * 60.0 / BPM * 60.0)
	for i in n:
		audio.set_transport(i / 60.0 * BPM / 60.0, BPM / level.bpm, true)
		await process_frame
		_clock += 1.0 / 60.0
	quit(0)
