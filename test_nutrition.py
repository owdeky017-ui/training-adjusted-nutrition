from nutrition import bmr, tdee

resting = bmr(78, 178, 22, "male")
print("bmr male   =", resting)
print("bmr female =", bmr(78, 178, 22, "female"))
print("tdee 1.55  =", tdee(resting, 1.55))
print("tdee 1.725 =", tdee(resting, 1.725))

from nutrition import bmr, tdee, targets

print("targets none  =", targets(78, resting, 1.55))
print("targets 1.5   =", targets(78, resting, 1.55, 1.5))
print("targets 1.0   =", targets(78, resting, 1.55, 1.0))
print("targets 0.6   =", targets(78, resting, 1.55, 0.6))
