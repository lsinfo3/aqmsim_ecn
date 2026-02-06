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
abr=1

buffer=20 # seconds
bandwidth=0.5 # MB/s
crosstraffic=False

bdp=$(echo "$bandwidth * 1000000 * ($routerDelay * 0.001 * 2)" | bc -l)
aqmBufferCapacity=$(echo "$bdp * 1.2" | bc -l)

aqm="DROPTAIL"

ebnCooldown=2
ebnMinTh=0.5
ebnMaxTh=0.8

# No experimental features, just DropTail
python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
    -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
    --droptailBufferCapacity $aqmBufferCapacity \
    -rebn "NONE" -cabr "BUFFER" \
    &

# Different AQM schemes with AQM-controlled adaptation
for aqm in "ARED" "PIE" "CODEL" "MORAIS"; do
    for clientAbrScheme in "REQUEST"; do
        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
        --droptailBufferCapacity $aqmBufferCapacity \
        -rebn "AQM" -cabr $clientAbrScheme \
        --ebnCooldown $ebnCooldown \
        --ebnMinTh $ebnMinTh \
        --ebnMaxTh $ebnMaxTh \
        &
    done
done

# Alternative AQM-controlled adaptation schemes
aqm="MORAIS"
for routerAbrScheme in "AQM" "AQMDROP"; do
    for clientAbrScheme in "REQUEST" "HYBRID"; do
        python3 simulation/main.py -r $runs -d $duration -bm $batchMeans \
        -bf $buffer -bw $bandwidth -aqm $aqm -ct $crosstraffic \
        --droptailBufferCapacity $aqmBufferCapacity \
        -rabr $routerAbrScheme -cabr $clientAbrScheme \
        --ebnCooldown $ebnCooldown \
        --ebnMinTh $ebnMinTh \
        --ebnMaxTh $ebnMaxTh \
        &
    done
done

wait