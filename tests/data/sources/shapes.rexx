/* makes sample files */
call open(log,'sys:out/log','w')
do i=1 to 60 while ~show(p,'PDRAWAREXX')
  address command 'c:Wait.31 1'
end
address command 'c:Wait.31 2'
call addlib('gdarexxsupport.library',0,-30)
call addlib('rexxsupport.library',0,-30)
address 'PDRAWAREXX'
call try 'pdm_AutoUpdate(0)'
/* five gradient types, each with an angle and an off-centre centre */
do t=1 to 5
  o = try('pdm_DrawRectangle('t*1.5-0.5',1,'t*1.5+0.7',2.5)')
  call try 'pdm_SetFillPattern('o','t',"Red","Yellow",8,30,20,-40)'
  call try 'translate(pdm_GetFillPattern('o'),"|","0a"x)'
end
do t=1 to 4
  o = try('pdm_DrawEllipse('t*1.7',4,0.7,0.5)')
  call try 'pdm_SetFillPattern('o','t+1',"Blue","White",12,0,0,0)'
end
g = try('pdm_DrawGrid(1,5,4,7,3,5)')
call try 'pdm_GetGridOrder('g')'
call try 'pdm_SetLineColor('g',"Red")'
call try 'pdm_SetLineWeight('g',2)'
g2 = try('pdm_DrawGrid(5,5,7,7,4,2)')
call try 'pdm_RotateObj('g2',20)'
do t=0 to 6
  call try 'pdm_InitPlot()'
  call try 'pdm_PlotLine("1' 7.5+t*0.3 '")'
  call try 'pdm_PlotLine("6' 7.5+t*0.3 '")'
  o = try('pdm_EndPlot()')
  call try 'pdm_SetLineWeight('o',3)'
  if t>0 then call try 'pdm_SetLinePattern('o','t',"0.2 0.1 0.05 0.1 0.3 0.15")'
  call try 'translate(pdm_GetLinePattern('o'),"|","0a"x)'
end
g3 = try('pdm_DrawGrid(6.5,7.5,8,9,3,5)')
call try 'pdm_SetGridOrder('g3',4,2)'
call try 'pdm_GetGridOrder('g3')'
call try 'pdm_UpdateScreen(1)'
call try 'pdm_SaveDocument("sys:out/shapes.pdraw")'
call try 'pdm_SelectAll()'
call try 'pdm_DefineClip("shapes")'
call try 'pdm_GetClipList()'
call try 'pdm_SaveClips("sys:out/shapes.clips")'
call try 'pdm_SetPSPrintMode(2)'
call print 'shapes'
call writeln(log,'end'); call close(log)
call open(d,'sys:out/done','w'); call close(d)
exit
print: procedure expose log
  parse arg name
  f='sys:out/'name'.ps'
  call try 'pdm_SetPSOutput("'f'")'
  call try 'pdm_PrintPagePS(1)'
  last=-1
  do i=1 to 10
    address command 'c:Wait.31 1'
    size=word(statef(f),2)
    if size > 0 & size = last then leave
    last=size
  end
  return
try: procedure expose log
  parse arg cmd
  signal on syntax
  interpret 'r =' cmd
  call writeln(log,cmd '->' r)
  return r
syntax:
  call writeln(log,cmd '-> ERROR' rc errortext(rc))
  return 0
