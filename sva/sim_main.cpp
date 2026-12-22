// Same loop as Verilator's own --binary main, plus writing the cover counts.
#include "Vtb_top.h"
#include "verilated.h"
#include "verilated_cov.h"
int main(int argc, char** argv) {
    VerilatedContext ctx;
    ctx.commandArgs(argc, argv);
    Vtb_top top{&ctx};
    while (!ctx.gotFinish()) {
        top.eval();
        if (!top.eventsPending()) break;
        ctx.time(top.nextTimeSlot());
    }
    top.final();
    VerilatedCov::write("cov.dat");
    return 0;
}
