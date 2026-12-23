/* Draws harbour.pdraw in Professional Draw 3.03 */
call open(log,'sys:out/harbour.log','w')
call try 'pdm_New()'
call try 'pdm_SetPageSize(1,6,4)'
call try 'pdm_SetPageName(1,"Harbour")'
call try 'pdm_SetAuthor("Pillow tests")'

/* Page 1: things that every version can draw */
o = box(0,0,6,2.4)
call paint o, "Cyan", "", 0
o = try('pdm_DrawEllipse(4.9,0.8,0.4,0.4)')
call paint o, "Yellow", "Red", 2
o = curve("0 2.4 0 0 0.3 -1;1.4 1.5 -0.5 0 0.4 0;2.2 1.9 -0.3 0 0.4 0;3.6 2.4 -0.6 0 0 0",1)
call paint o, "Green", "Black", 1
o = box(0,2.4,6,4)
call paint o, "Blue", "", 0
do n = 1 to 3
  x = n * 1.5 - 1
  o = curve(x 3.3+n*0.15 "0 0 0.2 -0.2;" x+0.6 3.3+n*0.15 "-0.2 -0.2 0.2 0.2;" x+1.2 3.3+n*0.15 "-0.2 0.2 0 0",0)
  call paint o, "", "White", 2
end
/* The boat */
o = lines("2.05 2.45;3.9 2.45;3.6 3;2.4 3")
call paint o, "Grey 47%", "Black", 3
o = lines("2.9 0.7;2.9 2.3;2 2.3")
call paint o, "White", "Black", 1.5
o = lines("3 0.9;3 2.3;3.8 2.3")
call paint o, "Grey 20%", "Black", 1.5
o = lines("2.95 2.45;2.95 0.6",0)
call paint o, "", "Black", 3
/* Portholes: rings, each made of two ellipses */
do n = 0 to 2
  ring = try('pdm_DrawEllipse('2.6+n*0.4',2.72,0.13,0.13)')
  call paint ring, "Yellow", "Black", 1
  hole = try('pdm_DrawEllipse('2.6+n*0.4',2.72,0.07,0.07)')
  call paint hole, "Yellow", "Black", 1
  call try 'pdm_SelectObj('ring')'
  call try 'pdm_SelectAnother('hole')'
  call try 'pdm_CompoundObj()'
end
/* The lighthouse */
o = lines("5 1.4;5.4 1.4;5.6 3;4.8 3")
call paint o, "White", "Black", 1
o = lines("4.95 1.8;5.45 1.8;5.5 2.2;4.9 2.2")
call paint o, "Red", "Black", 1
o = box(5.02,1.15,5.38,1.4)
call paint o, "Grey 73%", "Black", 1
/* A leaning fish and a tilted net */
o = try('pdm_DrawEllipse(0.8,3.1,0.4,0.15)')
call paint o, "Magenta", "Black", 1
call try 'pdm_RotateObj('o',-25,0.8,3.1)'
o = try('pdm_DrawGrid(4,3.1,4.7,3.7,4,5)')
call paint o, "Grey 60%", "Yellow", 0.5
call try 'pdm_RotateObj('o',12,4.35,3.4)'
/* Letters from Blocks.pdfont */
call try 'pdm_InitText("Blocks",36)'
call try 'pdm_Text("PAD Oig",0.3,0.75)'
call try 'pdm_UnselectObj()'

/* Page 2: things that are new in version 3 */
call try 'pdm_CreatePage(2,1)'
call try 'pdm_SetPageSize(2,6,4)'
call try 'pdm_GotoPage(2)'
do n = 0 to 3
  x = 0.3 + n * 1.4
  o = lines(x "1.2;" x+0.3 "0.4;" x+0.6 "1.2;" x+0.9 "0.4",0)
  call paint o, "", "Black", 14
  call try 'pdm_SetLineJoin('o','n')'
end
o = box(0.3,1.6,1.5,2.4)
call paint o, "UNNAMED RGB 3 9 12", "UNNAMED RGB 12 2 7", 6
ring = try('pdm_DrawEllipse(2.6,2,0.7,0.4)')
hole = try('pdm_DrawEllipse(2.6,2,0.4,0.2)')
do n = 1 to 2
  o = word(ring hole,n)
  call try 'pdm_SetFillPattern('o',2,"Red","Yellow",9,0,25,-25)'
  call try 'pdm_SetLineColor('o',"Black")'
end
call try 'pdm_SelectObj('ring')'
call try 'pdm_SelectAnother('hole')'
call try 'pdm_CompoundObj()'
o = curve("3.8 2.4 0 0 0 -1;5.6 2.4 0 -1 -0.3 0.3;4.7 2 0.3 0 -0.3 0",1)
call try 'pdm_SetFillPattern('o',3,"Green","UNNAMED RGB 15 12 4",12,60,0,0)'
call try 'pdm_SetLinePattern('o',6,"0.2 0.1 0.05 0.1")'
call try 'pdm_SetLineWeight('o',3)'
call try 'pdm_InitText("Blocks",60)'
call try 'pdm_Text("ADO",0.3,3.6)'
o = try('pdm_DrawEllipse(5.8,3.6,0.6,0.6)')     /* over the edge of the page */
call paint o, "Cyan", "Blue", 4
call try 'pdm_UnselectObj()'

call try 'pdm_SaveDocument("sys:out/harbour.pdraw")'
call try 'pdm_GotoPage(1)'
call try 'pdm_SavePage(1,"sys:out/harbour.page")'
call try 'pdm_SelectAll()'
call try 'pdm_DefineClip("Harbour")'
call try 'pdm_GotoPage(2)'
call try 'pdm_SelectAll()'
call try 'pdm_DefineClip("New things")'
call try 'pdm_SaveClips("sys:out/harbour.clips")'
call close(log)
return 0

box: procedure expose log
  parse arg left,top,right,bottom
  return try('pdm_DrawRectangle('left','top','right','bottom')')
lines: procedure expose log
  parse arg points,closed
  call try 'pdm_InitPlot()'
  do while points ~= ''
    parse var points point ';' points
    call try 'pdm_PlotLine("'point'")'
  end
  if closed = 0 then return try('pdm_EndPlot()')
  return try('pdm_ClosePlot()')
curve: procedure expose log
  parse arg points,closed
  call try 'pdm_InitPlot()'
  do while points ~= ''
    parse var points point ';' points
    call try 'pdm_PlotBezier("'point'")'
  end
  if closed = 0 then return try('pdm_EndPlot()')
  return try('pdm_ClosePlot()')
paint: procedure expose log
  parse arg object, fill, line, weight
  if fill = '' then call try 'pdm_SetFillPattern('object',0)'
  else call try 'pdm_SetFillPattern('object',1,"'fill'")'
  if line ~= '' then call try 'pdm_SetLineColor('object',"'line'")'
  call try 'pdm_SetLineWeight('object','weight')'
  return
try: procedure expose log
  parse arg cmd
  signal on syntax
  interpret 'r =' cmd
  call writeln(log,cmd '->' translate(r,'|','0a'x))
  return r
syntax:
  call writeln(log,cmd '-> ERROR' rc errortext(rc))
  return 0
