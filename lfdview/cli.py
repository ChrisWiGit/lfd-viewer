"""Command line: extracts one game into extracted/<game>/."""
import argparse
import concurrent.futures as cf
import json
import os
import sys

from .briefings import build_briefings
from .cockpits import build_cockpits
from .films import build_films, build_sequences
from .games import GAMES, detect_game, write_games_js
from .images import build_images
from .lfd import find_resource_dir, lfd_files
from .models import build_models
from .music import build_music
from .pilot import build_pilot_names
from .resources import Resources
from .sound import build_sounds
from .subtitles import build_fonts

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the viewer folder

_RES = None  # per worker process: ((res_dir, game), Resources)


def work(args):
    """Worker job for one archive: its images and (optionally) its films. Runs in a separate
    process, so it stays a module-level function (picklable under spawn on Windows)."""
    global _RES
    res_dir, game, lfd, out_dir, films = args
    if _RES is None or _RES[0] != (res_dir, game):
        _RES = ((res_dir, game), Resources(res_dir, game))
    res = _RES[1]
    imgs = build_images(res, lfd, out_dir)
    fl = build_films(res, lfd, out_dir) if films else []
    return lfd, imgs, fl


def main():
    ap = argparse.ArgumentParser(description='Extracts images, animations, films and sounds from LFD archives.')
    ap.add_argument('game_dir', help='game folder (contains RESOURCE/*.LFD)')
    ap.add_argument('--game', choices=sorted(GAMES), help='game id (default: detected automatically)')
    ap.add_argument('--no-films', action='store_true', help='skip films (much faster)')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1), help='worker processes')
    a = ap.parse_args()

    res_dir = find_resource_dir(a.game_dir)
    if not res_dir:
        sys.exit('No *.LFD files found. Pass the folder that contains RESOURCE/.')
    game = a.game or detect_game(a.game_dir, res_dir)
    if not game:
        sys.exit('Could not tell which game this is. Pass --game (%s).' % ', '.join(sorted(GAMES)))
    if not GAMES[game]['supported']:
        sys.exit('%s was detected, but it is not supported yet.' % GAMES[game]['title'])
    cfg = GAMES[game]

    data_root = os.path.join(HERE, 'extracted')
    out = os.path.join(data_root, game)
    os.makedirs(out, exist_ok=True)
    lfds = [os.path.basename(f)[:-4].upper() for f in lfd_files(res_dir)]
    print('%s: %d archives in %s' % (cfg['title'], len(lfds), res_dir))

    res = Resources(res_dir, game)
    sounds = build_sounds(res, out)
    print('%d sounds written as WAV' % len(sounds))
    models = build_models(res, out, [a.game_dir, os.path.dirname(os.path.abspath(res_dir))],
                          cfg['posters'].get('models'))
    print('%d 3D models' % len(models))
    music = build_music(res, out, [a.game_dir, os.path.dirname(os.path.abspath(res_dir))])
    print('%d music pieces and MIDI effects' % len(music))
    fonts = build_fonts(res, out)
    print('%d fonts' % len(fonts))
    brf = build_briefings(a.game_dir, game, out)
    print('%d mission briefings' % len(brf))
    seqs = build_sequences(res, out)
    print('%d scene sequences' % len(seqs))
    build_pilot_names(a.game_dir, game, out)
    cp = build_cockpits(a.game_dir, game, out)
    if cp:
        print('%d cockpit views, %d instrument sprites, %d flight bitmap frames' % (len(cp['views']), len(cp['sprites']), len(cp['bitmaps'])))

    manifest, films = [], []
    jobs = [(res_dir, game, l, out, not a.no_films) for l in lfds]
    done = 0
    with cf.ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for lfd, imgs, fl in ex.map(work, jobs):
            manifest += imgs
            films += fl
            done += 1
            print('[%d/%d] %s: %d images, %d films' % (done, len(lfds), lfd, len(imgs), len(fl)), flush=True)

    manifest.sort(key=lambda x: (x['l'], x['n']))
    films.sort(key=lambda x: (x['lfd'], x['name']))
    with open(os.path.join(out, 'manifest.js'), 'w', encoding='utf-8') as fo:
        fo.write('window.LFD_IMAGES=' + json.dumps(manifest, separators=(',', ':')) + ';')
    if not a.no_films:
        os.makedirs(os.path.join(out, 'films'), exist_ok=True)
        with open(os.path.join(out, 'films', 'index.js'), 'w', encoding='utf-8') as fo:
            fo.write('window.LFD_FILMS=' + json.dumps(films, separators=(',', ':')) + ';')

    def cockpit_poster(cp):
        # the forward view of the game's main craft
        vs = [v for v in (cp or {}).get('views', []) if v.get('png')]
        v = next((v for v in vs if v['craft'] in ('XWING', 'TIEFTR') and v['view'] == 0), vs[0] if vs else None)
        return 'extracted/%s/cockpit/%s' % (game, v['png']) if v else None

    def poster(kind):
        p = cfg['posters'].get(kind)
        if kind in ('films', 'models'):
            f = os.path.join(out, 'poster-%s.png' % kind)
            ok = films if kind == 'films' else models
            return 'extracted/%s/poster-%s.png' % (game, kind) if ok and os.path.exists(f) else None
        m = next((x for x in manifest if p and (x['l'], x['n']) == p[:2]), None)
        return m['f'][len(m['f']) // 2] if m else None

    write_games_js(data_root, game, dict(
        title=cfg['title'], year=cfg['year'],
        images=sum(1 for x in manifest if x['t'] == 'DELT'),
        animations=sum(1 for x in manifest if x['t'] == 'ANIM'),
        films=len(films), films_with_sound=sum(1 for x in films if x['snd']),
        sounds=len(sounds), models=len(models), music=len(music), music_fx=sum(1 for m in music if m['k'] == 'effects'), briefings=len(brf), scenes=len(seqs), cockpits=len(cp['views']) if cp else 0,
        posters=dict({k: poster(k) for k in ('images', 'animations', 'films', 'models')}, cockpits=cockpit_poster(cp)),
    ), keep=('films', 'films_with_sound') if a.no_films else ())
    print('Done: %d images/animations, %d films, %d sounds, %d models. Open index.html.'
          % (len(manifest), len(films), len(sounds), len(models)))
