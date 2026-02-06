# https://stackoverflow.com/a/22644006
# kill the younglings
trap "exit" INT TERM
trap "kill 0" EXIT

clear&&
# https://stackoverflow.com/questions/3004811/how-do-you-run-multiple-programs-in-parallel-from-a-bash-script
for buffer in 20 75; do
    for bandwidth in 5 10; do
        for aqm in true false; do
            python simulation/main.py -r 10 -d 600 -bm false -bf $buffer -bw $bandwidth -aqm $aqm&
        done
    done
done 
wait