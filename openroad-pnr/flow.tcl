read_lef $::env(PNR_TECH_LEF)
read_lef $::env(PNR_MACRO_LEF)
read_liberty $::env(PNR_LIBERTY_FILE)
read_verilog $::env(PNR_NETLIST)
link_design $::env(PNR_TOP_MODULE)
if {$::env(PNR_SDC_FILE) ne ""} {
    read_sdc $::env(PNR_SDC_FILE)
} else {
    set port [get_ports $::env(PNR_CLOCK_PORT)]
    if {[llength $port] != 1 || [lsearch -exact [all_inputs] [lindex $port 0]] < 0} {
        error "clock-port must select one input"
    }
    create_clock -name core_clock -period $::env(PNR_CLOCK_PERIOD_NS) $port
}
if {[llength [all_clocks]] == 0} { error "No clock defined" }

initialize_floorplan -site $::env(PNR_SITE_NAME) -utilization $::env(PNR_UTIL_PCT) -aspect_ratio 1.0 -core_space 2.0
make_tracks
place_pins -hor_layer metal3 -ver_layer metal2
global_placement
detailed_placement
global_route
set_wire_rc -layer metal3
estimate_parasitics -placement
if {[llength [find_timing_paths -path_delay max]] == 0} { error "No constrained setup paths" }
puts "PNR_TIMING"
report_checks -path_delay max -digits 6
report_wns -digits 6
report_tns
write_def /pnr/result.def
puts "PNR_COMPLETE"
