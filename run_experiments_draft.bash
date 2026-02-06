# https://stackoverflow.com/a/22644006
# kill the younglings
trap "exit" INT TERM
trap "kill 0" EXIT

clear&&

duration=600
runs=30
routerDelay=20 # milliseconds
batchMeans=False
mtu=1294

# === Base parameters ===
for buffer in 20; do # seconds
    for bandwidth in 0.5; do # MB/s
        for crosstraffic in True False; do

            if [ $crosstraffic ]; then
                bandwidth=$(echo "$bandwidth * 10" | bc -l)
            fi

            # AQM buffer capacity
            for factor in 1.0 1.2 1.5 3.0; do
                bdp=$(echo "$bandwidth * 1000000 * ($routerDelay * 0.001 * 2)" | bc -l)
                aqmBufferCapacity=$(echo "$bdp * $factor" | bc -l)

                # BASE PARAMETER MULTIPLIER: 8

                # === DROPTAIL ===
                aqm="DROPTAIL"

                python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic\
                --droptailBufferCapacity $aqmBufferCapacity \
                &

                # ===== DROPTAIL with EBN  ====
                for routerEbnScheme in "BUFFER"; do
                    for clientAbrScheme in "EBN" "HYBRID"; do
                        for ebnCooldown in 2 3; do
                            for ebnMinTh in 0.3 0.5; do
                                for ebnMaxTh in 0.7 0.8; do
                                    python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                                    -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic\
                                    --droptailBufferCapacity $aqmBufferCapacity \
                                    --routerEbnScheme $routerEbnScheme \
                                    --clientAbrScheme $clientAbrScheme \
                                    --ebnCooldown $ebnCooldown \
                                    --ebnMinTh $ebnMinTh \
                                    --ebnMaxTh $ebnMaxTh \
                                    &
                                done
                            done
                        done
                    done
                done
                # DROPTAIL SCENARIOS: 1 + (1 * 2 * 2 * 3 * 3) = 1 + 54 = 55
                # DROPTAIL SCENARIOS (shortened): 1 + (1 * 2 * 2 * 2 * 2) = 1 + 16 = 17

                # ===== PIE =====
                aqm="PIE"

                pieQdelay1=15 # Default
                for pieQdelay in 10 $pieQdelay1 20; do

                    pieMaxBurst1=150 # Default
                    for pieMaxBurst in 100 $pieMaxBurst1 200; do

                        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        --pieQdelay $pieQdelay \
                        --pieMaxBurst $pieMaxBurst \
                        --pieBufferCapacity $aqmBufferCapacity \
                        &

                        # ===== PIE with EBN  ====
                        # for routerEbnScheme in "BUFFER" "AQM" "AQMDROP"; do
                        #     for clientAbrScheme in "EBN" "HYBRID"; do
                        #         for ebnCooldown in 2 3; do
                        #             for ebnMinTh in 0.3 0.5; do
                        #                 for ebnMaxTh in 0.7 0.8; do
                        #                     python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        #                     -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        #                     --pieQdelay $pieQdelay \
                        #                     --pieMaxBurst $pieMaxBurst \
                        #                     --pieBufferCapacity $aqmBufferCapacity \
                        #                     --routerEbnScheme $routerEbnScheme \
                        #                     --clientAbrScheme $clientAbrScheme \
                        #                     --ebnCooldown $ebnCooldown \
                        #                     --ebnMinTh $ebnMinTh \
                        #                     --ebnMaxTh $ebnMaxTh \
                        #                     &
                        #                 done
                        #             done
                        #         done
                        #     done
                        # done
		            done
	            done
                # PIE SCENARIOS: 3 * 3 * (1 + (3 * 2 * 3 * 3 * 3)) = 9 + 1458 = 1467
                # PIE SCENARIOS (shortened): 3 * 3 * 1 = 9

                # ==== CoDel ====
                aqm="CODEL"

                codelTarget1=5 # Default
                for codelTarget in 2 $codelTarget1 10; do

                    codelInterval1=100 # Default
                    for codelInterval in $codelInterval1 150 200; do

                        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        --codelTarget $codelTarget \
                        --codelInterval $codelInterval \
                        --codelBufferCapacity $aqmBufferCapacity \
                        &

                        # ===== CoDel with EBN  ====
                        # for routerEbnScheme in "BUFFER" "AQM" "AQMDROP"; do
                        #     for clientAbrScheme in "EBN" "HYBRID"; do
                        #         for ebnCooldown in 2 3; do
                        #             for ebnMinTh in 0.3 0.5; do
                        #                 for ebnMaxTh in 0.7 0.8; do
                        #                     python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        #                     -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        #                     --codelTarget $codelTarget \
                        #                     --codelInterval $codelInterval \
                        #                     --codelBufferCapacity $aqmBufferCapacity \
                        #                     --routerEbnScheme $routerEbnScheme \
                        #                     --clientAbrScheme $clientAbrScheme \
                        #                     --ebnCooldown $ebnCooldown \
                        #                     --ebnMinTh $ebnMinTh \
                        #                     --ebnMaxTh $ebnMaxTh \
                        #                     &
                        #                 done
                        #             done
                        #         done
                        #     done
                        # done
		            done
		        done
                # CODEL SCENARIOS: 3 * 3 * (1 + (3 * 2 * 3 * 3 * 3)) = 9 + 1458 = 1467
                # CODEL SCENARIOS (shortened): 3 * 3 * 1 = 9

                # ==== Morais ====
                aqm="MORAIS"

                for moraisMinTh in 20 30 50; do
                    for moraisMaxTh in 100 150 200; do

                        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        --moraisMinTh $moraisMinTh \
                        --moraisMaxTh $moraisMaxTh \
                        --moraisBufferCapacity $aqmBufferCapacity \
                        &

                        # ===== Morais with EBN  ====
                        # for routerEbnScheme in "BUFFER" "AQM" "AQMDROP"; do
                        #     for clientAbrScheme in "EBN" "HYBRID"; do
                        #         for ebnCooldown in 2 3; do
                        #             for ebnMinTh in 0.3 0.5; do
                        #                 for ebnMaxTh in 0.7 0.8; do
                        #                     python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        #                     -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        #                     --moraisMinTh $moraisMinTh \
                        #                     --moraisMaxTh $moraisMaxTh \
                        #                     --moraisBufferCapacity $aqmBufferCapacity \
                        #                     --routerEbnScheme $routerEbnScheme \
                        #                     --clientAbrScheme $clientAbrScheme \
                        #                     --ebnCooldown $ebnCooldown \
                        #                     --ebnMinTh $ebnMinTh \
                        #                     --ebnMaxTh $ebnMaxTh \
                        #                     &
                        #                 done
                        #             done
                        #         done
                        #     done
                        # done
		            done
		        done
                # MORAIS SCENARIOS: 3 * 3 * (1 + (3 * 2 * 3 * 3 * 3)) = 9 + 1458 = 1467
                # MORAIS SCENARIOS (shortened): 3 * 3 * 1 = 9

                # ===== ARED =====
                aqm="ARED"

                for delayTarget in 0.02; do # seconds
                    for interval in 0.5; do # seconds

                        
                        minTh1=$(echo "if (5 * $mtu > $delayTarget * $bandwidth * 1000000 / 2) 5 * $mtu else $delayTarget * $bandwidth * 1000000 / 2" | bc -l) # Default
                        minTh2=$(echo "1/6 * $aqmBufferCapacity" | bc -l) # akhtar2014interaction
                        for minTh in $minTh1 $minTh2; do

                            
                            maxTh1=$(echo "3 * $minTh" | bc -l) # Default
                            maxTh2=$aqmBufferCapacity # akhtar2014interaction
                            for maxTh in $maxTh1 $maxTh1; do
                                
                                
                                maxP1=0.02 # Default
                                maxP2=0.04 # akhtar2014interaction
                                for maxP in $maxP1 $maxP2; do

                                    
                                    wq1=$(echo "1 - e(-1/($bandwidth * 1000000 / $mtu))" | bc -l) # Default
                                    for wq in $wq1; do

                                        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                                        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                                        --aredBufferCapacity $aqmBufferCapacity \
                                        --aredDelayTarget $delayTarget \
                                        --aredInterval $interval \
                                        --aredMinTh $minTh \
                                        --aredMaxTh $maxTh \
                                        --aredMaxP $maxP \
                                        --aredWq $wq \
                                        &

                                        # ===== ARED with EBN (ONLY DEFAULT ARED PARAMETERS) ====
                                        # for routerEbnScheme in "BUFFER" "AQM" "AQMDROP"; do
                                        #     for clientAbrScheme in "EBN" "HYBRID"; do
                                        #         for ebnCooldown in 2 3; do
                                        #             for ebnMinTh in 0.3 0.5; do
                                        #                 for ebnMaxTh in 0.7 0.8; do
                                        #                     python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                                        #                     -bf $buffer -bw $bandwidth -aqm "ARED" -ct $crosstraffic \
                                        #                     --aredBufferCapacity $aqmBufferCapacity \
                                        #                     --aredDelayTarget $delayTarget \
                                        #                     --aredInterval $interval \
                                        #                     --aredMinTh $minTh \
                                        #                     --aredMaxTh $maxTh \
                                        #                     --aredMaxP $maxP \
                                        #                     --aredWq $wq \
                                        #                     --routerEbnScheme $routerEbnScheme \
                                        #                     --clientAbrScheme $clientAbrScheme \
                                        #                     --ebnCooldown $ebnCooldown \
                                        #                     --ebnMinTh $ebnMinTh \
                                        #                     --ebnMaxTh $ebnMaxTh \
                                        #                     &
                                        #                 done
                                        #             done
                                        #         done
                                        #     done
                                        # done
                                    done
                                done
                            done
                        done
                    done
                done
                # ===== ARED with EBN (shortened) (only default ARED params) ====
                for routerEbnScheme in "BUFFER" "AQM" "AQMDROP"; do
                    for clientAbrScheme in "EBN" "HYBRID"; do
                        for ebnCooldown in 2 3; do
                            for ebnMinTh in 0.3 0.5; do
                                for ebnMaxTh in 0.7 0.8; do
                                    python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                                    -bf $buffer -bw $bandwidth -aqm "ARED" -ct $crosstraffic \
                                    --aredBufferCapacity $aqmBufferCapacity \
                                    --routerEbnScheme $routerEbnScheme \
                                    --clientAbrScheme $clientAbrScheme \
                                    --ebnCooldown $ebnCooldown \
                                    --ebnMinTh $ebnMinTh \
                                    --ebnMaxTh $ebnMaxTh \
                                    &
                                done
                            done
                        done
                    done
                done
                # ARED SCENARIOS : (1 * 1 * 2 * 2 * 1 * (1 + (3 * 2 * 3 * 3 * 3))) = 652
                # ARED SCENARIOS (shortened): (1 * 1 * 2 * 2 * 1) + (3 * 2 * 2 * 2 * 2) = 28
            done
        done
    done
done

# TOTAL SCENARIOS: 10 * (55 + 1467 + 1467 + 1467 + 652) = 51080
# TOTAL RUNS = TOTAL SCENARIOS * 30 = 51080 * 30 = 1.532.400
# POSSIBLE RUNTIME: 1.532.400 * 120s = 183.888.000s = 3.064.800min = 51080h = 2128d = 6y

# TOTAL SCENARIOS (shortened): 8 * (17 + 9 + 9 + 9 + 28) = 576
# TOTAL RUNS (shortened): TOTAL SCENARIOS * 30 = 576 * 30 = 17280
# POSSIBLE RUNTIME(shortened): (74400/2 * 10s) + (74400/2 * 120s) = 1123200s = 18720min = 312h = 13d
wait
