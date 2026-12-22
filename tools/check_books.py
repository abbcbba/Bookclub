"""books.js를 검사한다. 문제가 있으면 줄 번호와 함께 알려 주고 실패(종료 코드 1)한다.

실행: python3 tools/check_books.py
GitHub Actions가 books.js를 올릴 때마다 자동으로 실행한다. (.github/workflows/books.yml)

검사하는 것
  - 쉼표 빠짐·괄호 짝 같은 JS 문법 (node가 있으면 실제로 읽어 봄)
  - 한 줄이 한 권인지, 줄이 [20 으로 시작하는지 (앞에 공백이 있으면 이미지 스크립트가 그 책을 건너뜀)
  - 15칸이 다 있는지, 칸마다 적는 법(README 표)에 맞는지
  - 날짜순인지, ISBN 13자리 체크숫자가 맞는지, GUIDES 파일이 있는지
오류(✗)는 실패로 처리하고, 경고(!)는 알려 주기만 한다.
"""
import datetime, json, pathlib, re, shutil, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PATH = ROOT / 'books.js'

KIND = {'문학', '논픽션'}
GENRES = {'장편소설', '소설집', '희곡', '시', '동화·청소년', '에세이·회고', '과학·의학',
          '철학·사상', '사회·시사', '역사·인문', '실용·자기계발'}
FIELDS = ['모임 연도', '모임 날짜', '제목', '저자', '쪽수', '원어', '원작 발표연도', '분류',
          '노벨문학상', '여성 저자', '노벨상 수상연도', '세부 장르', 'KDC', '출판사', 'ISBN']

errors, warnings = [], []


def err(line, msg):
    errors.append((line, msg))


def warn(line, msg):
    warnings.append((line, msg))


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def isbn_ok(s):
    if not re.fullmatch(r'\d{13}', s):
        return False
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(s[:12]))
    return (10 - total % 10) % 10 == int(s[12])


def check_row(n, r):
    if len(r) != 15:
        err(n, f'칸이 {len(r)}개입니다. 15개여야 합니다. (빠지거나 남는 칸이 없는지 확인)')
        return
    year, date, title, author, pages, lang, orig, kind, nobel, female, nyear, genre, kdc, pub, isbn = r
    this_year = datetime.date.today().year

    if not is_int(year) or not 2021 <= year <= this_year + 1:
        err(n, f'모임 연도 {year!r}: 2021~{this_year + 1} 사이 숫자여야 합니다. (따옴표 없이)')
    if not isinstance(date, str) or not re.fullmatch(r'\d\d\.\d\d', date):
        err(n, f'모임 날짜 {date!r}: "01.08"처럼 따옴표 안에 두 자리 월.일로 적습니다.')
    elif is_int(year):
        try:
            datetime.date(year, int(date[:2]), int(date[3:]))
        except ValueError:
            err(n, f'모임 날짜 {date!r}: 없는 날짜입니다.')
    for name, v in (('제목', title), ('저자', author), ('원어', lang)):
        if not isinstance(v, str) or not v.strip():
            err(n, f'{name}이(가) 비었거나 따옴표가 없습니다.')
    if not is_int(pages) or pages <= 0:
        err(n, f'쪽수 {pages!r}: 0보다 큰 숫자여야 합니다.')
    if not is_int(orig) or orig > this_year + 1:
        err(n, f'원작 발표연도 {orig!r}: 숫자여야 합니다. (기원전은 음수)')
    if kind not in KIND:
        err(n, f'분류 {kind!r}: "문학" 또는 "논픽션"만 됩니다.')
    if nobel not in (0, 1) or not is_int(nobel):
        err(n, f'노벨문학상 {nobel!r}: 1 또는 0입니다.')
    if female not in (0, 1, 2) or not is_int(female):
        err(n, f'여성 저자 {female!r}: 1 여성 · 0 남성 · 2 위원회·공저입니다.')
    if not is_int(nyear):
        err(n, f'노벨상 수상연도 {nyear!r}: 숫자여야 합니다. 없으면 0')
    elif nobel == 1 and not 1901 <= nyear <= this_year:
        err(n, f'노벨문학상이 1인데 수상연도가 {nyear}입니다.')
    elif nobel == 0 and nyear != 0:
        err(n, f'노벨문학상이 0인데 수상연도가 {nyear}입니다. 0으로 적거나 노벨문학상을 1로 바꾸세요.')
    if genre not in GENRES:
        err(n, f'세부 장르 {genre!r}: 정해진 이름 중 하나여야 합니다. ({" · ".join(sorted(GENRES))})')
    if not isinstance(kdc, (int, float)) or isinstance(kdc, bool) or not 0 <= kdc < 1000:
        err(n, f'KDC {kdc!r}: 000~999 사이 숫자여야 합니다. (따옴표 없이)')
    if not isinstance(pub, str):
        err(n, f'출판사 {pub!r}: 따옴표로 감쌉니다. 모르면 ""')
    if not isinstance(isbn, str):
        err(n, f'ISBN {isbn!r}: 따옴표로 감쌉니다. 모르면 ""')
    elif isbn and not isbn_ok(isbn):
        err(n, f'ISBN {isbn!r}: 13자리 숫자가 아니거나 체크숫자가 맞지 않습니다. 오타를 확인하세요.')


def main():
    if not PATH.exists():
        print('books.js가 없습니다.')
        return 1
    lines = PATH.read_text(encoding='utf-8').split('\n')

    # const D=[ ... ]; 구간 찾기
    try:
        start = next(i for i, l in enumerate(lines) if l.strip().startswith('const D=['))
        end = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == '];')
    except StopIteration:
        print('✗ books.js에서 "const D=[" 와 "];" 줄을 찾지 못했습니다.')
        return 1

    rows, row_lines = [], []
    for i in range(start + 1, end):
        n, raw = i + 1, lines[i]
        s = raw.strip()
        if not s or s.startswith('//'):
            continue
        if not raw.startswith('[20'):
            if s.startswith('[20'):
                err(n, '줄 앞에 공백이 있습니다. 이미지 스크립트가 이 책을 건너뛰니 공백을 지우세요.')
            else:
                err(n, '책 한 권이 한 줄에 [20…] 형태로 들어가야 합니다. 줄이 나뉘었거나 엉뚱한 글자가 있습니다.')
            continue
        body = s
        has_comma = body.endswith(',')
        if has_comma:
            body = body[:-1].rstrip()
        try:
            r = json.loads(body)
        except json.JSONDecodeError as e:
            hint = ''
            if '"' not in body and "'" in body:
                hint = ' 작은따옴표(\') 대신 큰따옴표(")를 쓰세요.'
            err(n, f'이 줄을 읽을 수 없습니다: {e.msg} ({e.colno}번째 글자 근처).{hint} 따옴표·쉼표·괄호를 확인하세요.')
            continue
        if not isinstance(r, list):
            err(n, '대괄호 [ ] 로 감싼 한 줄이어야 합니다.')
            continue
        rows.append((n, r))
        row_lines.append((n, has_comma))
        check_row(n, r)

    # 쉼표: 마지막 줄을 뺀 모든 줄 끝에 쉼표
    for n, has_comma in row_lines[:-1]:
        if not has_comma:
            err(n, '줄 끝에 쉼표(,)가 없습니다. 다음 책과 합쳐져서 목록에서 사라집니다.')

    # 날짜순·중복
    seen = {}
    for (pn, p), (n, r) in zip(rows, rows[1:]):
        if len(p) == 15 and len(r) == 15 and (str(r[0]), str(r[1])) < (str(p[0]), str(p[1])):
            warn(n, f'날짜순이 아닙니다. ({p[0]}.{p[1]} 다음에 {r[0]}.{r[1]}) 맨 아래에 추가하는 게 규칙입니다.')
    for n, r in rows:
        if len(r) == 15:
            key = (r[0], r[1])
            if key in seen:
                warn(n, f'{seen[key]}번째 줄과 모임 날짜가 같습니다. ({r[0]}.{r[1]})')
            seen.setdefault(key, n)

    titles = {r[2] for _, r in rows if len(r) == 15}

    # 실제 JS로 읽어 보기 (브라우저와 같은 결과인지)
    node = shutil.which('node')
    if node:
        js = r'''
const fs=require('fs'),vm=require('vm');
const ctx={};
try{vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8')+
 ';this.__r={D:typeof D!=="undefined"?D:null,G:typeof GUIDES!=="undefined"?GUIDES:null,E:typeof ERA_NOTES!=="undefined"};',ctx);}
catch(e){const m=(e.stack||'').match(/evalmachine\.<anonymous>:(\d+)/);console.log(JSON.stringify({error:e.message,line:m?+m[1]:null}));process.exit(0);}
const r=ctx.__r;console.log(JSON.stringify({n:Array.isArray(r.D)?r.D.length:null,guides:r.G,era:r.E}));
'''
        out = subprocess.run([node, '-e', js, str(PATH)], capture_output=True, text=True)
        try:
            res = json.loads(out.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            res = {'error': (out.stderr or out.stdout).strip()[:300], 'line': None}
        if 'error' in res:
            err(res.get('line') or 0, f'브라우저가 books.js를 읽지 못합니다 (JS 문법 오류): {res["error"]}')
        else:
            if res['n'] is None:
                err(0, 'const D 목록을 찾지 못했습니다.')
            elif res['n'] != len(rows) and not errors:
                err(0, f'브라우저에서는 {res["n"]}권, 줄로 세면 {len(rows)}권입니다. 쉼표가 빠진 줄이 있는지 보세요.')
            if not res['era']:
                warn(0, 'ERA_NOTES가 없습니다. 보관본(archive.html)에서 쓰입니다.')
            for t, v in (res['guides'] or {}).items():
                if t not in titles:
                    warn(0, f'GUIDES의 "{t}"와 같은 제목의 책이 목록에 없습니다. 버튼이 나오지 않습니다.')
                f = v[0] if isinstance(v, list) and v else None
                if not f or not (ROOT / f).exists():
                    err(0, f'GUIDES의 "{t}" 페이지 파일 {f!r}이(가) 저장소에 없습니다.')
    else:
        warn(0, 'node가 없어 JS 문법 검사를 건너뛰었습니다.')

    def show(mark, items):
        for n, msg in sorted(items, key=lambda x: x[0]):
            where = f'{n}번째 줄' if n else 'books.js'
            print(f'{mark} {where}: {msg}')
            if n:
                print(f'    {lines[n - 1].strip()[:110]}')

    show('✗', errors)
    show('!', warnings)
    if errors:
        print(f'\n오류 {len(errors)}개, 경고 {len(warnings)}개. 위 줄을 고친 뒤 다시 올려 주세요.')
        return 1
    print(f'✓ books.js 이상 없음: {len(rows)}권' + (f' (경고 {len(warnings)}개)' if warnings else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
