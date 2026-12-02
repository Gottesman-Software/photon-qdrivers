if (!exists("ARG1") || !exists("ARG2")) {
    print "usage: gnuplot -c plot_jss_scalability.gp scalability.csv output.pdf"
    exit error
}

datafile = ARG1
outfile = ARG2

set terminal pdfcairo enhanced color font "Helvetica,9" size 6.7in,5.0in
set output outfile
set datafile separator comma
set key outside top center horizontal samplen 2 spacing 1.1
set border 3 linewidth 0.8
set tics nomirror
set grid xtics ytics back linewidth 0.4 linecolor rgb "#d3d7da"
set logscale x 2
set format x "%.0f"
set xrange [6:5500]
set multiplot layout 2,1 margins 0.11,0.98,0.11,0.91 spacing 0.10,0.12

set ylabel "Median latency (ms)"
set logscale y 10
set format y "%g"
set yrange [0.05:80]
unset xlabel
plot datafile every ::1 using 1:13:14:15 with yerrorlines dashtype 2 linewidth 1.5 pointtype 9 pointsize 0.55 linecolor rgb "#78694b" title "Envelope serialization", \
     datafile every ::1 using 1:10:11:12 with yerrorlines linewidth 1.5 pointtype 5 pointsize 0.55 linecolor rgb "#47796c" title "RTL lowering", \
     datafile every ::1 using 1:6:7:8 with yerrorlines linewidth 1.5 pointtype 7 pointsize 0.55 linecolor rgb "#355f7a" title "Compile"

unset key
unset logscale y
set format y "%g"
set yrange [0:4700]
set xlabel "Compiled instructions"
set ylabel "Peak Python allocation (KiB)"
plot datafile every ::1 using 1:19 with linespoints linewidth 1.5 pointtype 7 pointsize 0.55 linecolor rgb "#4f5b62" notitle

unset multiplot
unset output
