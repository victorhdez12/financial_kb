# Cerrojos de directorio con el PID del dueño (lo cargan actualizar.sh y los *_gestor.sh con `source`).
# Un cerrojo es huérfano si su dueño ya no vive. La edad solo cuenta para cerrojos antiguos, sin fichero pid.
# Motivo (7-dic): con el Mac dormido, la semanal del 6-dic pasó de 4 h de reloj aunque seguía viva; la regla de
# edad la dio por huérfana y la diaria arrancó a la vez sobre el mismo warehouse.
cerrojo_huerfano() {   # $1 = directorio, $2 = minutos (solo sin pid)
  [ -d "$1" ] || return 1
  if [ -f "$1/pid" ]; then
    ! kill -0 "$(cat "$1/pid" 2>/dev/null)" 2>/dev/null
  else
    [ -n "$(find "$1" -maxdepth 0 -mmin +"$2" 2>/dev/null)" ]
  fi
}
cerrojo_tomar() {      # $1 = directorio; 0 si se toma
  mkdir "$1" 2>/dev/null || return 1
  echo $$ > "$1/pid"
}
cerrojo_soltar() { rm -f "$1/pid"; rmdir "$1" 2>/dev/null; }
