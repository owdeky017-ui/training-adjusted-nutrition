from domain.load import session_rpe, tanaka_hr_max, trimp

print("session_rpe(7.5, 60) =", session_rpe(7.5, 60))
print("tanaka_hr_max(22)    =", tanaka_hr_max(22))
print("trimp male           =", trimp(60, 150, 60, tanaka_hr_max(22), "male"))
print("trimp female         =", trimp(60, 150, 60, tanaka_hr_max(22), "female"))
print("trimp no heart rate  =", trimp(60, None, 60, 192.6, "male"))
