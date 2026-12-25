extends SceneTree
## Offline shot renderer for the trailer. Boots the real game and renders chosen beats of real runs
## frame by frame, so a slow machine still gives smooth footage.
##
##   godot --path . --resolution 1920x1080 --fixed-fps 30 -s res://tools/trailer/capture.gd -- \
##         <shots.json> <out dir> --save=<dir with replays/> [--only=a,b] [--every=N]
##
## Each shot: {name, level, mode: "replay" | "record", take (record: 0-based), from, to (master beats),
##   rate (1 = the level plays at TRAILER_BPM), hud, letterbox, track (tape the camera follows), cam:
##   [[beat, x, y, view size, yaw°, pitch°, fov° (0 = orthographic)], ...]}. Without `cam` the game's own
## cinematic director (replay) or play camera (record) frames the shot.
## "replay" plays the kept win; "record" plays the stored solution through the real recording loop.
## With --audio nothing is drawn: run it under --write-movie <x.avi> and it prints
## `mark <shot> <first movie frame> <frames>` so the effects (music muted) can be cut out of the movie's
## sound track, already at the trailer's pace.
## Frames go to <out>/<shot>/%05d.jpg; a finished shot has a `done` file and is skipped next time.

const TRAILER_BPM := 120.0
const STEP := 1.0 / 30.0
## Beats before a shot that the whole game (world, effects, widgets) runs; anything earlier is
## simulated only.
const RUN_IN_BEATS := 3.0

var _app: GameApp
var _clock := 0.0
var _fps := 30.0
var _out := ""
var _every := 1
var _audio_only := false
var _draw_ms := 0
var _jobs: Array[int] = []


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var only := PackedStringArray()
	for a: String in args:
		if a.begins_with("--save="):
			GameApp.storage_dir_override = a.trim_prefix("--save=")
		elif a.begins_with("--only="):
			only = a.trim_prefix("--only=").split(",")
		elif a.begins_with("--every="):
			_every = int(a.trim_prefix("--every="))
		elif a == "--audio":
			_audio_only = true
		elif a.begins_with("--fps="):
			_fps = float(a.trim_prefix("--fps="))
	_out = args[1]
	var shots: Array = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
	var main := (load("res://game/main.tscn") as PackedScene).instantiate()
	root.add_child(main)
	_app = main as GameApp
	await process_frame
	await process_frame
	_app.set_process(false)
	_app.set("_quality_auto", false)
	_app.audio.set("time_source", func() -> float: return _clock)
	_app.codex = null
	_app.audio.set_volumes(1.0, 0.0, 1.0)
	_app.audio.set_voice_options(AudioBase.VOICES_OFF, false, 0.0)
	for lv: LevelDef in _app.campaign.levels:
		_app.campaign.record_clear(lv.id)
	for sh: Dictionary in shots:
		if not only.is_empty() and not only.has(str(sh.name)):
			continue
		var dir := _out.path_join(str(sh.name))
		if not _audio_only and FileAccess.file_exists(dir.path_join("done")):
			continue
		DirAccess.make_dir_recursive_absolute(dir)
		var t0 := Time.get_ticks_msec()
		var n := await _shoot(sh, dir)
		for j: int in _jobs:
			WorkerThreadPool.wait_for_task_completion(j)
		_jobs.clear()
		if n > 0 and not _audio_only:
			FileAccess.open(dir.path_join("done"), FileAccess.WRITE).store_string(str(n))
		print("shot %s: %d frames, %.1f s (drawing %.1f s)" % [sh.name, n, (Time.get_ticks_msec() - t0) / 1000.0, _draw_ms / 1000.0])
		_draw_ms = 0
	quit(0)


func _step(dt: float) -> void:
	_clock += dt
	_app.frame(dt)


func _beat() -> float:
	if _app.replay_playback != null:
		return _app.replay_playback.beat()
	return _app.session.view().beat if _app.session != null else 0.0


func _leave() -> void:
	_app.input_script = Callable()
	_app.end_replay_silently()
	_app.on_intent(UiIntent.simple(UiIntentType.OPEN_CAMPAIGN))


func _shoot(sh: Dictionary, dir: String) -> int:
	_leave()
	var id := str(sh.level)
	var from := float(sh.from)
	var to := float(sh.to)
	var record := str(sh.get("mode", "replay")) == "record"
	if record:
		if not await _start_take(id, int(sh.get("take", 0))):
			print("shot %s: could not start the take" % sh.name)
			return 0
	elif not _app.watch_replay(id):
		print("shot %s: no replay" % sh.name)
		return 0
	(_app.get("_ui_layer") as CanvasLayer).visible = bool(sh.get("hud", false))
	if not record and _app.world.has_method("cinema_director"):
		var plan: CinemaPlan = (_app.world.call("cinema_director") as CinemaDirector).plan
		for s: CinemaShot in plan.shots:
			s.letterbox = float(sh.get("letterbox", 0.0))
	var bpm: float = _app.campaign.level(id).bpm
	# One output frame advances rate * TRAILER_BPM/60/fps beats, whatever the level's own tempo is.
	var dt := float(sh.get("rate", 1.0)) * TRAILER_BPM / 60.0 / _fps * 60.0 / bpm
	Engine.time_scale = dt * _fps
	# Fast-forward without drawing, then a few drawn frames so particles and eased values settle.
	var warm := maxi(4, int(0.8 * _fps)) if bool(sh.get("hud", false)) else 6
	warm = mini(warm, int(from * 60.0 / bpm / dt))
	RenderingServer.render_loop_enabled = false
	_skip_to(from - RUN_IN_BEATS, bpm)
	while _beat() < from - warm * dt * bpm / 60.0 - 1e-4:
		_step(minf(STEP, maxf(1e-3, (from - _beat()) * 60.0 / bpm - warm * dt)))
	for i in warm:
		_step(dt)
		await process_frame
	RenderingServer.render_loop_enabled = not _audio_only
	if OS.has_environment("TRAILER_MSAA"):
		root.msaa_3d = int(OS.get_environment("TRAILER_MSAA")) as Viewport.MSAA
	var total := roundi((to - from) * 60.0 / bpm / dt)
	if _audio_only:
		print("mark %s %d %d" % [sh.name, Engine.get_process_frames(), total])
		for i in total:
			_step(dt)
			await process_frame
		return total
	var n := 0
	var t0 := Time.get_ticks_msec()
	for i in total:
		if i % _every == 0:
			_aim(sh, from + (to - from) * i / total)
			await RenderingServer.frame_post_draw
			var img := root.get_texture().get_image()
			var path := dir.path_join("%05d.jpg" % n)
			_jobs.append(WorkerThreadPool.add_task(func() -> void: img.save_jpg(path, 0.96)))
			n += 1
		_step(dt)
		if _app.session == null and _app.replay_playback == null:
			break
	Engine.time_scale = 1.0
	_draw_ms = Time.get_ticks_msec() - t0
	return n


## Record takes 0..n of the stored solution through the real loop; returns with take n recording.
func _start_take(id: String, take: int) -> bool:
	var plan := GameBot.load_plan("res://data/levels/solutions/%s.json" % id)
	if plan == null or not _app.play_level(id):
		return false
	_app.call("_close_card")
	_app.set("_story", &"")
	_app.dialogue.set("process_mode", Node.PROCESS_MODE_DISABLED)
	var s := _app.session
	s.act(SessionAction.START)
	_app.input_script = func(tick: int, ctx: GameBot.BotContext) -> Variant:
		return plan.takes[ctx.index].inputs.call(tick, ctx) if ctx.index < plan.takes.size() else null
	for t in take + 1:
		if not GameBot._configure(s, plan.takes[t], t, []):
			return false
		s.act(SessionAction.RECORD)
		_app.set("_take_tick", 0)
		while s.phase == SessionPhase.COUNTIN:
			s.advance(STEP)
		s.drain_cues()
		if t == take:
			return s.phase == SessionPhase.RECORDING
		while s.phase == SessionPhase.RECORDING:
			_sim_tick(s)
		while s.resolving:
			s.advance(STEP)
			await process_frame
		s.act(SessionAction.SKIP)
		if not s.act(SessionAction.COMMIT):
			return false
		s.drain_cues()
		s.drain_events()
	return false


## One recorded tick without the world, exactly as GameApp._run_local_ticks samples it.
func _sim_tick(s: GameSession) -> void:
	var ctx := GameBot.BotContext.new()
	ctx.tick = int(_app.get("_take_tick"))
	ctx.index = s.active_index
	ctx.snap = s.current_frame().snap
	ctx.self_actor = GameBot._live_actor(ctx.snap)
	var inp: Variant = _app.input_script.call(ctx.tick, ctx)
	s.tick_local(inp if inp is PlayerInput else GameBot.idle_input())
	_app.set("_take_tick", ctx.tick + 1)


func _skip_to(beat: float, bpm: float) -> void:
	if beat <= 0.0:
		return
	var r := _app.replay_playback
	if r != null:
		r.advance(beat * 60.0 / bpm)
		r.drain_events()
		return
	var s := _app.session
	while s.phase == SessionPhase.RECORDING and _beat() < beat:
		_sim_tick(s)
	s.drain_events()


## Place the camera from the shot's keyframes, after the world has framed the frame its own way.
func _aim(sh: Dictionary, beat: float) -> void:
	if not sh.has("cam"):
		return
	var keys: Array = sh.cam
	var a: Array = keys[0]
	var b: Array = keys[0]
	for k: Array in keys:
		if float(k[0]) <= beat:
			a = k
			b = k
		else:
			b = k
			break
	var u := 0.0
	if float(b[0]) > float(a[0]):
		u = smoothstep(0.0, 1.0, (beat - float(a[0])) / (float(b[0]) - float(a[0])))
	var v: Array[float] = []
	for i in range(1, 7):
		v.append(lerpf(float(a[i]), float(b[i]), u))
	var at := Vector2(v[0], v[1])
	if sh.has("track"):
		# x and y are then offsets from the tracked self.
		var f: Object = _app.replay_playback.current_frame() if _app.replay_playback != null else _app.session.current_frame()
		var p: ActorSnap = f.get("prev").actor(int(sh.track))
		var q: ActorSnap = f.get("snap").actor(int(sh.track))
		if p != null and q != null:
			at += Vector2(p.x, p.y).lerp(Vector2(q.x, q.y), float(f.get("alpha")))
	var cam: Camera3D = _app.world.get("camera")
	var yaw := deg_to_rad(v[3])
	var pitch := deg_to_rad(v[4])
	var look := Vector3(at.x, float(sh.get("height", 0.0)), at.y)
	var back := Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch))
	# Framed for 16:9: a shorter window shows the same picture with less above and below.
	var band := float(root.size.y) / float(root.size.x) * 16.0 / 9.0
	var dist := 60.0
	if v[5] > 0.0:
		dist = v[2] / (2.0 * tan(deg_to_rad(v[5]) * 0.5))
		cam.projection = Camera3D.PROJECTION_PERSPECTIVE
		cam.fov = rad_to_deg(2.0 * atan(tan(deg_to_rad(v[5]) * 0.5) * band))
		cam.near = 0.1
		cam.far = 400.0
	else:
		cam.projection = Camera3D.PROJECTION_ORTHOGONAL
		cam.size = v[2] * band
	_fit_backdrop(cam, v[2], v[5], yaw)
	cam.global_transform = Transform3D(Basis(), look + back * dist).looking_at(look, Vector3.UP)


## The painted plate behind the level is sized for the isometric camera; refit it to a perspective one,
## sliding it a little with the yaw so orbits have parallax.
func _fit_backdrop(cam: Camera3D, _size: float, fov: float, yaw: float) -> void:
	var plate: MeshInstance3D = _app.world.get("backdrop")
	if plate == null or not plate.visible or fov <= 0.0:
		return
	var tex := (plate.material_override as StandardMaterial3D).albedo_texture
	var d := 200.0
	var h := 2.0 * d * tan(deg_to_rad(fov) * 0.5) * 1.35
	var w := h * float(tex.get_width()) / float(tex.get_height())
	var vw := 2.0 * d * tan(deg_to_rad(fov) * 0.5) * float(root.size.x) / float(root.size.y)
	if w < vw * 1.25:
		h *= vw * 1.25 / w
		w = vw * 1.25
	(plate.mesh as QuadMesh).size = Vector2(w, h)
	var slide := clampf(sin(yaw - PI / 4.0), -1.0, 1.0) * (w - vw) * 0.5
	plate.position = Vector3(slide, 0.0, -d)
