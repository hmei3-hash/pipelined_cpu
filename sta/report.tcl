# Default report of sta.sh: the worst setup path in the typical corner,
# then the worst setup and hold slack of every corner.
report_checks -path_delay max -scenes tt -fields {fanout capacitance slew} -digits 3

foreach c {ss tt ff} {
  foreach {name type} {setup max hold min} {
    set p [lindex [find_timing_paths -path_delay $type -scenes $c] 0]
    puts "$c $name [get_property $p slack]"
  }
}
