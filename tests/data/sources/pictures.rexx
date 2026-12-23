/* Makes pictures.pdraw: a second page that shows three bitmaps and an EPS file, two of them turned */
call open(log,'sys:out/pictures.log','w')
call try 'pdm_New()'
call try 'pdm_SetComment("Turned pictures")'
call try 'pdm_SetPageSize(1,6,4)'
call try 'pdm_CreatePage(2,1)'
call try 'pdm_SetPageSize(2,6,4)'
call try 'pdm_GotoPage(2)'
call try 'pdm_DrawRectangle(0.5,0.5,1.5,1.5)'
call try 'pdm_ImportBM("PDSys:picture.iff",2,0.5)'
eps = try('pdm_ImportEPSF("PDSys:picture.eps",4.5,0.5)')
call try 'pdm_RotateObj('eps',-20)'
turned = try('pdm_ImportBM("PDSys:picture2.iff",0.5,2.5)')
call try 'pdm_RotateObj('turned',30)'
call try 'pdm_ImportBM("PDSys:picture.iff",3,2.5)'
call try 'pdm_SaveDocument("sys:out/pictures.pdraw")'
call close(log)
return 0
try: procedure expose log
  parse arg cmd
  signal on syntax
  interpret 'r =' cmd
  call writeln(log,cmd '->' translate(r,'|','0a'x))
  return r
syntax:
  call writeln(log,cmd '-> ERROR' rc errortext(rc))
  return 0
