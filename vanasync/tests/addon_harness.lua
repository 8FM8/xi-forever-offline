-- (0.6.0) A stand-in game for vanasync.lua: the add-on's own code runs against fake Ashita objects (see test_vanasync060.py).
T = 0; PSTATUS = 0; NMEM = 1; mobs = {}; inbox = {}; sentlog = {}; vols = {}
local sock = { settimeout=function() end, setpeername=function() end, close=function() end,
  send=function(_, d) sentlog[#sentlog+1] = d end, receive=function() return table.remove(inbox, 1) end }
socket = { gettime=function() return T end, udp=function() return sock end }
package.preload['socket'] = function() return socket end
package.preload['common'] = function() return {} end
package.preload['hud'] = function() error('no hud in test') end
addon = {}
handlers = {}
ashita = { events = { register = function(ev, _, fn) handlers[ev] = fn end } }
bit = { band=function(a,b) return a & b end, lshift=function(a,b) return a << b end, rshift=function(a,b) return a >> b end }
GetPlayerEntity = function() return { Status = PSTATUS } end
local party = { GetMemberIsActive=function(_, i) return i < NMEM and 1 or 0 end,
  GetMemberServerId=function(_, i) return 1000 + i end, GetMemberZone=function() return 100 end,
  GetMemberName=function() return 'Hurami' end }
local ent = { GetSpawnFlags=function(_, i) return mobs[i] and 0x10 or 0 end,
  GetStatus=function(_, i) return mobs[i] and mobs[i].status or 0 end,
  GetHPPercent=function(_, i) return mobs[i] and mobs[i].hp or 0 end,
  GetClaimStatus=function(_, i) return mobs[i] and mobs[i].claim or 0 end }
local MM = { GetParty=function() return party end, GetEntity=function() return ent end,
  GetPlayer=function() return { GetLoginStatus=function() return 2 end } end }
AshitaCore = { GetMemoryManager=function() return MM end, GetInstallPath=function() return '' end,
  GetPacketManager=function() return { AddIncomingPacket=function(_, id, b) vols[#vols+1] = {T, b[7]} end } end }
print = function() end
dofile(SRC)
handlers.load()
function step(dt, reply)
  T = T + dt
  if reply then inbox[#inbox+1] = reply end
  handlers.d3d_present()
end
function battle() local d = sentlog[#sentlog] return d and d:find('"battle":true') ~= nil end
function lastvol() local v = vols[#vols] return v and v[2] end
