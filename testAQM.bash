# https://stackoverflow.com/a/22644006
# kill the younglings
trap "exit" INT TERM
trap "kill 0" EXIT

clear&&

duration=600
runs=1
routerDelay=20 # milliseconds
batchMeans=False
mtu=1294

for buffer in 20; do # seconds
    for bandwidth in 0.5; do # MB/s
        for crosstraffic in False; do

            # if [ $crosstraffic ]; then
            #     bandwidth=$(echo "$bandwidth * 10" | bc -l)
            # fi

            bdp=$(echo "$bandwidth * 1000000 * ($routerDelay * 0.001 * 2)" | bc -l)

            aqmBufferCapacity1=$(echo "$bdp * 1.2" | bc -l)
            for aqmBufferCapacity in $aqmBufferCapacity1; do

                # === DROPTAIL ===
                aqm="DROPTAIL"

                python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic\
                --droptailBufferCapacity $aqmBufferCapacity \
                &

                # ===== PIE =====
                aqm="PIE"

                # Default
                pieQdelay1=15
                for pieQdelay in $pieQdelay1; do

                    # Default
                    pieMaxBurst1=150
                    for pieMaxBurst in $pieMaxBurst1; do

                        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        --pieQdelay $pieQdelay \
                        --pieMaxBurst $pieMaxBurst \
                        --pieBufferCapacity $aqmBufferCapacity \
                        &
		            done
	            done

                # ==== CoDel ====
                aqm="CODEL"

                # Default
                codelTarget1=5
                for codelTarget in $codelTarget1; do

                    # Default
                    codelInterval1=100
                    for codelInterval in $codelInterval1; do

                        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        --codelTarget $codelTarget \
                        --codelInterval $codelInterval \
                        --codelBufferCapacity $aqmBufferCapacity \
                        &
		            done
		        done

                # ==== Morais ====
                aqm="MORAIS"

                # Default
                moraisMinTh1=20
                for moraisMinTh in $moraisMinTh1; do

                    # Default
                    moraisMaxTh1=100
                    for moraisMaxTh in $moraisMaxTh1; do

                        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
                        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
                        --moraisMinTh $moraisMinTh \
                        --moraisMaxTh $moraisMaxTh \
                        --moraisBufferCapacity $aqmBufferCapacity \
                        &
		            done
		        done

                # ===== ARED =====
                aqm="ARED"

                for delayTarget in 0.02; do # seconds
                    for interval in 0.5; do # seconds

                        # Default
                        minTh1=$(echo "if (5 * $mtu > $delayTarget * $bandwidth * 1000000 / 2) 5 * $mtu else $delayTarget * $bandwidth * 1000000 / 2" | bc -l)
                        # akhtar2014interaction
                        minTh2=$(echo "1/6 * $aqmBufferCapacity" | bc -l)
                        for minTh in $minTh1; do

                            # Default
                            maxTh1=$(echo "3 * $minTh" | bc -l)
                            # akhtar2014interaction
                            maxTh2=$aqmBufferCapacity
                            for maxTh in $maxTh1; do
                                
                                # Default
                                maxP1=0.02
                                # akhtar2014interaction
                                maxP2=0.04
                                for maxP in $maxP1; do

                                    # Default
                                    wq1=$(echo "1 - e(-1/($bandwidth * 1000000 / $mtu))" | bc -l)
                                    # akhtar2014interaction
                                    wq2=0.006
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
                                    done
                                done
                            done
                        done
                    done
                done
            done
        done
    done
done
wait
