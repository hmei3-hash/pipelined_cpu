// 64-iteration counted loop: steady-state branch-prediction check
        ADDI X1, X31, #0
        ADDI X2, X31, #64
LOOP:   ADDI X3, X3, #3
        ADDI X1, X1, #1
        SUBS X31, X1, X2
        B.LT LOOP
        ADDI X4, X4, #1        // delay slot (executed every iteration)
        B #0
