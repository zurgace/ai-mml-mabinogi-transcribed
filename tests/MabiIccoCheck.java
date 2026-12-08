import java.io.FileInputStream;

import jp.fourthline.mmlTools.MMLEventList;
import jp.fourthline.mmlTools.MMLNoteEvent;
import jp.fourthline.mmlTools.MMLScore;
import jp.fourthline.mmlTools.MMLScoreSerializer;
import jp.fourthline.mmlTools.MMLTempoEvent;
import jp.fourthline.mmlTools.MMLTrack;

/**
 * Prints what MabiIcco's own parser reads from an .mmi file or from game MML, for test_mabiicco.py.
 * Compiled against a MabiIcco checkout you supply; no MabiIcco code is part of mabiscribe.
 *
 *   MabiIccoCheck mmi FILE   the first track of a score, then the game MML MabiIcco makes from it
 *   MabiIccoCheck game MML   one MML@...; text as pasted into the game
 */
public class MabiIccoCheck {
    public static void main(String[] args) throws Exception {
        MMLTrack track;
        if (args[0].equals("mmi")) {
            MMLScore score = new MMLScore();
            try (FileInputStream in = new FileInputStream(args[1])) {
                new MMLScoreSerializer(score).parse(in);
            }
            track = score.getTrack(0);
            print(track);
            track = score.toGeneratedScore(true).getTrack(0);
            System.out.println("game " + track.getMabiMML());
            System.out.println("rank " + track.mmlRankFormat());
        } else {
            print(new MMLTrack().setMML(args[1]));
        }
    }

    static void print(MMLTrack track) {
        for (MMLTempoEvent t : track.getGlobalTempoList()) {
            System.out.println("tempo " + t.getTickOffset() + " " + t.getTempo());
        }
        int part = 0;
        for (MMLEventList list : track.getMMLEventList()) {
            for (MMLNoteEvent n : list.getMMLNoteEventList()) {
                System.out.println("note " + part + " " + n.getTickOffset() + " " + n.getEndTick() + " "
                        + n.getNote() + " " + n.getVelocity());
            }
            part++;
        }
    }
}
