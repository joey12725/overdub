extends SceneTree
## Headless: plays stored solutions and keeps each win as a replay for tools/trailer/capture.gd.
##
##   godot --headless --path . -s res://tools/trailer/make_replays.gd -- <save dir> <level id>...

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var store := ReplayStore.new(args[0].path_join("replays"))
	var bad := 0
	for i: int in range(1, args.size()):
		var errors: Array[String] = []
		var plan := GameBot.load_plan("res://data/levels/solutions/%s.json" % args[i], errors)
		var level := ContentData.load_level(args[i], errors)
		var run := GameBot.run_bot_detailed(level, plan.takes, null, errors) if plan != null and level != null else null
		if run == null or not run.outcome.win:
			bad += 1
			print("replay %s FAILED: %s" % [args[i], ", ".join(errors)])
			continue
		var s := run.session
		var tapes := s.committed_tapes
		if s.pending_tape != null:
			tapes.append(s.pending_tape)
		var rec := store.record_win(level, s.loadout, tapes, s.boss_memory, s.resolution, 0, errors)
		if rec == null:
			bad += 1
		print("replay %s: %s takes=%d %s" % [args[i], "kept" if rec != null else "NOT KEPT", tapes.size(), ", ".join(errors)])
	quit(1 if bad > 0 else 0)
