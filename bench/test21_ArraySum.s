// Fill A[0..31] = i*3, then sum with a load immediately consumed (load-use)
        ADDI X0, X31, #0        // i*8
        ADDI X1, X31, #0        // value
        ADDI X2, X31, #256      // end
FILL:   STUR X1, [X0, #0]
        ADDI X1, X1, #3
        ADDI X0, X0, #8
        SUBS X31, X0, X2
        B.LT FILL
        NOP
        ADDI X0, X31, #0
        ADDI X5, X31, #0        // sum
SUM:    LDUR X6, [X0, #0]
        ADDS X5, X5, X6         // load-use: 1 interlock bubble per iteration
        ADDI X0, X0, #8
        SUBS X31, X0, X2
        B.LT SUM
        NOP
        STUR X5, [X31, #512]
        CBZ X31, DONE
        NOP
        ADDI X7, X31, #1        // skipped
DONE:   B #0
        NOP
