# TalentC Premium Vision
import re

def predict_brain(q):
    numbers = [float(x) for x in re.findall(r"-?\d+\.?\d*", str(q))]
    if len(numbers) < 2:
        return "Type predict: 10,12,15,19"
    steps = [numbers[i + 1] - numbers[i] for i in range(len(numbers) - 1)]
    step = sum(steps) / len(steps)
    nxt = numbers[-1] + step
    return (
        f"Numbers: {numbers}\n"
        f"Average step: {step:.2f}\n"
        f"Next: {nxt:.2f}, {nxt + step:.2f}, {nxt + 2 * step:.2f}"
    )

def robot_brain(q, backup):
    return backup.gsk_backup(
        "Robotics project help. Give parts, sensors, motors, power, simple code idea, "
        "safety, and cheap materials available in Zimbabwe: " + str(q)
    )