"""Old (60 s storyboard) seconds <-> new seconds timed to the vo3 narration (66 s)."""
import numpy as np
VO_OFF = 0.4
DUR = 66.0
KN = np.array([(0, 0), (5.3, 5.8), (9.8, 10.3), (13.2, 13.4), (17.0, 17.6), (23.0, 26.2), (29.0, 33.8),
               (34.0, 40.0), (38.0, 43.3), (43.0, 47.5), (48.0, 52.6), (53.4, 59.1), (60.0, 66.0)], float)
def new(t_old):
    return float(np.interp(t_old, KN[:, 0], KN[:, 1]))
def old(t_new):
    return float(np.interp(t_new, KN[:, 1], KN[:, 0]))
