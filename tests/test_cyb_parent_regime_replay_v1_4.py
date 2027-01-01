import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import cyb_parent_regime_replay_v1_4 as replay

def fixtures(n=210):
    weekly=[];features=[]
    for i in range(n):
        d=f"2010-01-{(i%28)+1:02d}"
        # Use ordered synthetic weekly labels; the replay only requires aligned axes.
        period=f"{2010+i//52:04d}-W{i%52+1:02d}"
        close=1000.0+i
        weekly.append({"period":period,"end":period,"close":str(close),"low":str(close-5)})
        features.append({"date":period,"ema40":str(close-10),"ema120":str(close-20),
                         "ema200":str(close-30),"ema40_slope_8w":"1.0",
                         "ema60_slope_13w":"1.0"})
    return weekly,features

class ParentReplayTests(unittest.TestCase):
    def test_three_week_confirmation_and_episode(self):
        weekly,features=fixtures()
        for i in range(len(features)-6,len(features)-3):
            c=float(weekly[i]["close"])
            features[i].update({"ema40":str(c+10),"ema120":str(c+20),
                                "ema40_slope_8w":"-1.0","ema60_slope_13w":"-1.0"})
        out=replay.replay_parent_regime(weekly,features)
        for i in range(len(features)-3,len(features)):
            c=float(weekly[i]["close"])
            features[i].update({"ema40":str(c+10),"ema120":str(c+20),
                                "ema40_slope_8w":"-1.0","ema60_slope_13w":"-1.0"})
        out=replay.replay_parent_regime(weekly,features)
        self.assertEqual(out[-4]["confirmed_parent_regime"],"TOP_TRANSITION")
        self.assertEqual(out[-3]["confirmed_parent_regime"],"TOP_TRANSITION")
        self.assertEqual(out[-2]["confirmed_parent_regime"],"TOP_TRANSITION")
        self.assertEqual(out[-1]["confirmed_parent_regime"],"BEAR_REGIME")
        self.assertNotEqual(out[-1]["parent_episode_id"],out[-4]["parent_episode_id"])

    def test_neutral_week_does_not_flip_confirmed_regime(self):
        weekly,features=fixtures()
        out=replay.replay_parent_regime(weekly,features)
        c=float(weekly[-1]["close"])
        features[-1].update({"ema40":str(c-10),"ema120":str(c+20),
                             "ema40_slope_8w":"-1.0","ema60_slope_13w":"1.0"})
        out2=replay.replay_parent_regime(weekly,features)
        self.assertEqual(out2[-1]["candidate_environment"],"NEUTRAL")
        self.assertEqual(out2[-1]["confirmed_parent_regime"],"BULL_REGIME")

    def test_date_axis_mismatch_rejected(self):
        weekly,features=fixtures()
        features[-1]["date"]="MISMATCH"
        with self.assertRaisesRegex(ValueError,"date axes"):
            replay.replay_parent_regime(weekly,features)

    def test_candidate_matrix_keeps_special_transition_states(self):
        network={"states":[
            {"id":"BT06","name":"假突破","family":"BOTTOM","definition":"test"},
            {"id":"TR02","name":"数据不足","family":"TRANSITION","definition":"test"}]}
        probe=[{"state_id":"BT06","weekly_hits":"0","contiguous_episodes":"0","first_hit":"","last_hit":""}]
        rows=replay.build_candidate_matrix(network,probe)
        self.assertEqual(rows[0]["coverage_bucket"],"ZERO_HIT")
        self.assertEqual(rows[1]["coverage_bucket"],"SPECIAL_TRANSITION")
        self.assertEqual(rows[0]["mutually_exclusive_assignment"],"NOT_VALIDATED")

if __name__=="__main__":unittest.main()
