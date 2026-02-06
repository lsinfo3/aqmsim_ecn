import matplotlib.pyplot as plt
import simulation.paths as paths

from matplotlib import rcParams

rcParams.update({"figure.autolayout": True, "font.size": 16, "figure.dpi": 300})

# plot for 240s exemplary but anything works really
buffer = [0, 90, 90 + 126 / 2, 90 + 126, 240]
quality = [1, 2, 3, 4]
resolution = ["360p", "480p", "720p", "1080p"]
plt.figure(figsize=(8, 4))
ax = plt.axes()
ax.set_xlim(0, 240)
ax.set_xlabel("Buffer size [s]")
ax.set_ylabel("Quality")
ax.stairs(quality, buffer, fill=True)
plt.yticks(quality, resolution)
plt.xticks(buffer)
# plt.gca().set_aspect(2.0)
plt.savefig(f"{paths.dirPlot}/quality-change.pdf")
