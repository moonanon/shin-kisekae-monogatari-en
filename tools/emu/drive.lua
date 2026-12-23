-- One headless run (GBA, Mesen 2): power on (or load PM_STATE), press PM_SEQ, shoot every distinct step, optionally save a
-- state, poke memory and dump it. Everything comes from environment variables set by tools/emu/drive.py:
--   PM_OUT     output dir (u<n>.png, log.txt, dumps)       PM_STATE   .mss to load first ('' = power on)
--   PM_SEQ     buttons: a,b,l,r,start,select,up,down,left,right ('none' waits one slot)
--   PM_WAIT    frames before the first press   PM_EVERY frames per slot   PM_HOLD frames a button is held
--   PM_TAIL    empty slots after the last press   PM_FRAMES run exactly this many frames (overrides the above)
--   PM_SET     "ADDR=VAL,..." bus (gbaMemory) writes once after the state loads; ADDR is hex (0x02000000 = EWRAM),
--              VAL decimal or 0x..; ADDR:h / ADDR:w suffix = 16 / 32 bit.   PM_POKE the same, every frame
--   PM_SAVE_TO write a Mesen savestate here at the end   PM_DUMP  ewram,iwram,vram,pal,oam,sram,rom -> <name>.bin
--   PM_SHOT    also shoot every N frames
--   PM_WATCH   "lo-hi" hex bus range: log writes to <out>/watch.log (frame addr value pc r0 r1 lr)
--   PM_TEXTLOG "reader,note" hex bus addresses of the two text loops: every string shown, once -> <out>/text.log:
--              `T frame address box-width style hex` (dialogue printer), `N frame address window-width - hex` (Note Mode)
--   PM_STATEPTR hex address of the pointer to the text state
--   PM_EXEC    hex bus address: log each execution to <out>/exec.log (frame, r0-r3, lr)
-- loadSavestate / createSavestate are only legal inside an exec callback, so both happen on the first instruction after
-- the frame in question.
local function env(name, default)
  local v = os.getenv(name)
  if v == nil or v == "" then return default end
  return v
end
local out = env("PM_OUT", ".")
local state_path = env("PM_STATE", "")
local every = tonumber(env("PM_EVERY", "30"))
local hold = tonumber(env("PM_HOLD", "4"))
local wait = tonumber(env("PM_WAIT", "10"))
local tail = tonumber(env("PM_TAIL", "3"))
local seq = {}
for s in env("PM_SEQ", ""):gmatch("[^,]+") do seq[#seq + 1] = s end
local total = tonumber(env("PM_FRAMES", "0"))
if total == 0 then total = wait + every * (#seq + tail) end
local shot_every = tonumber(env("PM_SHOT", "0"))
local mt = emu.memType

local function parse(spec)
  local list = {}
  for a, bits, v in (spec or ""):gmatch("(%x+):?(%a?)=([%w]+)") do
    list[#list + 1] = {tonumber(a, 16), bits, tonumber(v)}
  end
  return list
end
local function write(p)
  local a, bits, v = p[1], p[2], p[3]
  if bits == "h" then emu.write16(a, v, mt.gbaMemory)
  elseif bits == "w" then emu.write32(a, v, mt.gbaMemory)
  else emu.write(a, v, mt.gbaMemory) end
end
local sets, pokes = parse(env("PM_SET", "")), parse(env("PM_POKE", ""))

local log = assert(io.open(out .. "/log.txt", "w"))
local function say(s) log:write(s .. "\n"); log:flush(); print(s) end
local function shot(name)
  local f = assert(io.open(out .. "/" .. name .. ".png", "wb")); f:write(emu.takeScreenshot()); f:close()
end

local frames, loaded, ref, since, n_shot = 0, state_path == "", nil, 0, 0
if not loaded then
  local f = io.open(state_path, "rb")
  if not f then say("cannot read " .. state_path); emu.stop(1); return end
  local data = f:read("a"); f:close()
  ref = emu.addMemoryCallback(function()
    if frames >= 5 and not loaded then
      loaded = true
      emu.removeMemoryCallback(ref, emu.callbackType.exec, 0, 0x0FFFFFFF)
      emu.loadSavestate(data)
      for _, p in ipairs(sets) do write(p) end
      say("state loaded " .. state_path)
    end
  end, emu.callbackType.exec, 0, 0x0FFFFFFF)
end

emu.addEventCallback(function()
  if not loaded then return end
  local press = {}
  local at = since - wait
  if at >= 0 then
    local slot = at // every + 1
    if slot <= #seq and at % every < hold and seq[slot] ~= "none" then press[seq[slot]] = true end
  end
  emu.setInput(press, 0)
end, emu.eventType.inputPolled)

local state_ptr = tonumber(env("PM_STATEPTR", "03000148"), 16)
local textlog = env("PM_TEXTLOG", "")
if textlog ~= "" then
  local reader, note = textlog:match("(%x+),(%x+)")
  reader, note = tonumber(reader, 16), tonumber(note, 16)
  local tl, seen = assert(io.open(out .. "/text.log", "w")), {}
  local rd = function(a) return emu.read(a, mt.gbaMemory) end
  local function put(kind, at, width, style, bytes)
    local key = kind .. width .. table.concat(bytes)
    if #bytes == 0 or seen[key] then return end
    seen[key] = true
    tl:write(string.format("%s %d %08x %d %d %s\n", kind, since, at, width, style, table.concat(bytes))); tl:flush()
  end
  local open = {}                                  -- where each string being read is: a label inside a line has its own
  emu.addMemoryCallback(function()
    if not loaded then return end
    local p = emu.getState()["cpu.r4"]
    for i, pos in ipairs(open) do
      if p >= pos and p - pos <= 6 then open[i] = p; return end
    end
    local at, bytes = p, {}
    for _ = 1, 8 do                                -- our redirect
      local hi = rd(p + 1)
      if rd(p) ~= 2 or hi < 0x80 then break end
      p = p + ((hi - 0x80) * 256 + rd(p + 2)) * 2
    end
    table.insert(open, 1, p); open[5] = nil
    local i = p
    while i < p + 1200 do
      local b, n = rd(i), 1
      if b == 0 then break end
      if b == 2 then local c = rd(i + 1); n = c < 0x10 and 2 or c == 0x17 and 6 or c == 0x19 and 4 or 3
      elseif b >= 0x81 and b <= 0x98 then n = 2 end
      for k = 0, n - 1 do bytes[#bytes + 1] = string.format("%02x", rd(i + k)) end
      i = i + n
    end
    local st = emu.read32(state_ptr, mt.gbaMemory)
    put("T", at, rd(st + 0x1e), rd(st + 1), bytes)
  end, emu.callbackType.exec, reader, reader)
  local last = 0
  emu.addMemoryCallback(function()
    if not loaded then return end
    local s = emu.getState()
    local p, st = s["cpu.r0"], s["cpu.r6"]
    if p >= last and p - last <= 4 then last = p; return end
    last = p
    local i, bytes = p, {}
    while i < p + 400 and rd(i) ~= 0 do bytes[#bytes + 1] = string.format("%02x", rd(i)); i = i + 1 end
    put("N", p, 8 * rd(st + 6), 0, bytes)
  end, emu.callbackType.exec, note, note)
end

local watch = env("PM_WATCH", "")
if watch ~= "" then
  local lo, hi = watch:match("(%x+)-(%x+)")
  lo, hi = tonumber(lo, 16), tonumber(hi, 16)
  local wl = assert(io.open(out .. "/watch.log", "w"))
  emu.addMemoryCallback(function(addr, value)
    if not loaded then return end
    local s = emu.getState()
    wl:write(string.format("%d %08x %x pc=%08x r0=%08x r1=%08x lr=%08x\n", since, addr, value, s["cpu.r15"],
      s["cpu.r0"], s["cpu.r1"], s["cpu.r14"]))
    wl:flush()
  end, emu.callbackType.write, lo, hi)
end

-- PM_RWATCH="lo-hi": log reads of that bus range to <out>/rwatch.log as runs: frame, first addr, last addr, count, pc, lr.
local rwatch = env("PM_RWATCH", "")
if rwatch ~= "" then
  local lo, hi = rwatch:match("(%x+)-(%x+)")
  lo, hi = tonumber(lo, 16), tonumber(hi, 16)
  local rl = assert(io.open(out .. "/rwatch.log", "w"))
  local run = nil
  local function flush() if run then rl:write(string.format("%d %08x %08x %d pc=%08x lr=%08x\n", run[1], run[2], run[3], run[4], run[5], run[6])); run = nil end end
  emu.addMemoryCallback(function(addr, value)
    if not loaded or since < wait then return end
    if run and addr >= run[3] and addr - run[3] <= 4 and run[5] == emu.getState()["cpu.r15"] then
      run[3] = addr; run[4] = run[4] + 1
    else
      flush()
      local s = emu.getState()
      run = {since, addr, addr, 1, s["cpu.r15"], s["cpu.r14"]}
    end
  end, emu.callbackType.read, lo, hi)
  emu.addEventCallback(function() flush(); rl:flush() end, emu.eventType.endFrame)
end

local xaddr = env("PM_EXEC", "")
if xaddr ~= "" then
  local xl = assert(io.open(out .. "/exec.log", "w"))
  local a = tonumber(xaddr, 16)
  emu.addMemoryCallback(function()
    if not loaded then return end
    local s = emu.getState()
    local st = emu.read32(state_ptr, mt.gbaMemory)
    local f = {}
    if st >= 0x02000000 then for i = 0, 0x2f do f[#f + 1] = string.format("%02x", emu.read(st + i, mt.gbaMemory)) end end
    local r4 = s["cpu.r4"]
    local around = {}
    if r4 >= 0x02000000 and r4 < 0x08000000 then for i = -8, 7 do around[#around + 1] = string.format("%02x", emu.read(r4 + i, mt.gbaMemory)) end end
    local r6, at6 = s["cpu.r6"], {}
    if r6 >= 0x02000000 and r6 < 0x04000000 then for i = 0, 0x1f do at6[#at6 + 1] = string.format("%02x", emu.read(r6 + i, mt.gbaMemory)) end end
    xl:write(string.format("%d r0=%08x r1=%08x r2=%08x r3=%08x lr=%08x r4=%08x r6=%08x [r4-8..r4+7]=%s st=%08x %s [r6..r6+1f]=%s r7=%08x\n", since, s["cpu.r0"], s["cpu.r1"],
      s["cpu.r2"], s["cpu.r3"], s["cpu.r14"], r4, r6, table.concat(around), st, table.concat(f), table.concat(at6), s["cpu.r7"]))
    xl:flush()
  end, emu.callbackType.exec, a, a)
end

local DUMPS = {ewram = mt.gbaExtWorkRam, iwram = mt.gbaIntWorkRam, vram = mt.gbaVideoRam, pal = mt.gbaPaletteRam,
               oam = mt.gbaSpriteRam, sram = mt.gbaSaveRam, rom = mt.gbaPrgRom}
local SIZES = {ewram = 0x40000, iwram = 0x8000, vram = 0x18000, pal = 0x400, oam = 0x400, sram = 0x10000, rom = 0x800000}
local function dump(name)
  local t = DUMPS[name]
  if not t then say("unknown dump " .. name); return end
  local size = emu.getMemorySize and emu.getMemorySize(t) or 0
  if size == 0 then size = SIZES[name] end
  local bytes = {}
  for i = 0, size - 1 do bytes[#bytes + 1] = string.char(emu.read(i, t)) end
  local f = assert(io.open(out .. "/" .. name .. ".bin", "wb")); f:write(table.concat(bytes)); f:close()
  say(string.format("dumped %s (%d bytes)", name, size))
end

local finishing = false
local function save_soon()                         -- a callback on every instruction is slow: only from the last frame on
  local save_ref
  save_ref = emu.addMemoryCallback(function()
    if finishing == "saved" then return end
    finishing = "saved"
    emu.removeMemoryCallback(save_ref, emu.callbackType.exec, 0, 0x0FFFFFFF)
    local path = env("PM_SAVE_TO", "")
    local f = assert(io.open(path, "wb")); f:write(emu.createSavestate()); f:close()
    say("state saved " .. path)
    say("OK " .. since .. " frames")
    emu.stop(0)
  end, emu.callbackType.exec, 0, 0x0FFFFFFF)
end

emu.addEventCallback(function()
  frames = frames + 1
  if not loaded then return end
  since = since + 1
  for _, p in ipairs(pokes) do write(p) end
  if since == 1 then for _, p in ipairs(sets) do write(p) end end
  local at = since - wait
  if since == wait or (at >= 0 and at % every == every - 1) then
    n_shot = n_shot + 1
    shot("u" .. n_shot)
    local slot = at // every + 1
    say(string.format("u%d frame %d next=%s", n_shot, since, seq[slot] or "-"))
  end
  if shot_every > 0 and since % shot_every == 0 then shot("f" .. since) end
  if since >= total and not finishing then
    finishing = true
    shot("end")
    for d in env("PM_DUMP", ""):gmatch("%a+") do dump(d) end
    if env("PM_SAVE_TO", "") == "" then say("OK " .. since .. " frames"); emu.stop(0) else save_soon() end
  end
  if finishing == true and since >= total + 60 then
    local s = emu.getState()
    say(string.format("HANG cpu stopped: pc=%08x", s["cpu.r15"]))
    emu.stop(1)
  end
end, emu.eventType.endFrame)
