"""
抖音视频采集器
- 搜索关键词 → 获取视频列表
- 通过API获取视频详情+评论区
- 输出结构化JSON
"""
import sys, os, json, time, re
sys.stdout.reconfigure(encoding='utf-8')
from playwright.sync_api import sync_playwright

USER_DATA = os.path.join(os.path.dirname(__file__), "chrome_data")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
os.makedirs(USER_DATA, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

class DouyinScraper:
    def __init__(self, page, context):
        self.page = page
        self.context = context

    def ensure_login(self):
        """确保已登录"""
        self.page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=30000)
        self.page.wait_for_timeout(3000)
        self.page.goto("https://www.douyin.com/user/self", wait_until="domcontentloaded", timeout=20000)
        self.page.wait_for_timeout(3000)
        is_logged = self.page.evaluate(
            "() => { const t=document.body.innerText; return !t.includes('扫码登录') && (t.includes('作品')||t.includes('粉丝')); }"
        )
        if not is_logged:
            print("⚠️ 请扫码登录（浏览器窗口在左上角）...")
            self.page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=20000)
            self.page.wait_for_timeout(3000)
            self.page.wait_for_function(
                "() => { const t=document.body.innerText; return !t.includes('扫码登录')&&t.includes('投稿'); }",
                timeout=300000
            )
            print("✓ 登录完成")
        return True

    def search_videos(self, keyword, sort="time", max_results=20):
        """
        搜索视频，返回视频ID列表
        sort: "time"(最新发布), "popular"(最多点赞), "general"(综合)
        """
        # 抖音搜索排序走 URL 参数 sort_type：0=综合 1=最多点赞 2=最新发布
        sort_param = {"general": "0", "popular": "1", "time": "2"}.get(sort, "0")
        print(f"\n🔍 搜索: {keyword} (排序: {sort})")
        self.page.goto(f"https://www.douyin.com/search/{keyword}?type=general&sort_type={sort_param}",
                        wait_until="domcontentloaded", timeout=30000)
        self.page.wait_for_timeout(5000)

        video_ids = []
        clicked = set()

        for i in range(max_results):
            try:
                cards = self.page.locator('.search-result-card')
                count = cards.count()
                if i >= count:
                    # 滚动加载更多
                    self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    self.page.wait_for_timeout(3000)
                    cards = self.page.locator('.search-result-card')
                    count = cards.count()
                    if i >= count:
                        print(f"  已到达末尾，共 {count} 个结果")
                        break

                # 点击卡片
                card = cards.nth(i)
                # 确保可见
                card.scroll_into_view_if_needed()
                self.page.wait_for_timeout(500)
                card.click()
                self.page.wait_for_timeout(3000)

                # 从URL提取modal_id
                modal_match = re.search(r'modal_id=(\d+)', self.page.url)
                if modal_match:
                    vid = modal_match.group(1)
                    if vid not in clicked:
                        video_ids.append(vid)
                        clicked.add(vid)
                        print(f"  [{len(video_ids)}] ID={vid}")

                # 关闭modal
                self.page.keyboard.press('Escape')
                self.page.wait_for_timeout(1000)

            except Exception as e:
                print(f"  ⚠️ 卡片{i}处理失败: {e}")
                continue

        print(f"共获取 {len(video_ids)} 个视频ID")
        return video_ids

    def get_video_detail(self, video_id):
        """通过API获取视频详情"""
        api_url = f"https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id={video_id}&device_platform=webapp&aid=6383"
        try:
            # 必须先停在视频详情页：抖音详情接口校验 Referer，
            # 在搜索页 fetch 会返回 SPA HTML（<!DOCTYPE html>），只有视频页/首页才返回 JSON
            self.page.goto(f"https://www.douyin.com/video/{video_id}", wait_until="domcontentloaded", timeout=30000)
            self.page.wait_for_timeout(3000)
            data = self.page.evaluate(f"""async () => {{
                const res = await fetch('{api_url}', {{credentials: 'include'}});
                return await res.json();
            }}""")
            if data.get('status_code') != 0:
                return None

            aweme = data.get('aweme_detail', {})
            stats = aweme.get('statistics', {})
            author = aweme.get('author', {})
            # 封面：优先无水印原图 origin_cover，其次 cover
            video = aweme.get('video') or {}
            cover_list = (video.get('origin_cover') or video.get('cover') or {}).get('url_list') or []
            cover_url = cover_list[0] if cover_list else ''

            return {
                'video_id': aweme.get('aweme_id'),
                'url': f"https://www.douyin.com/video/{video_id}",
                'description': aweme.get('desc', ''),
                'cover_url': cover_url,
                'duration_seconds': (aweme.get('duration', 0) or 0) // 1000,
                'create_time': aweme.get('create_time'),
                'stats': {
                    'digg_count': stats.get('digg_count', 0),
                    'comment_count': stats.get('comment_count', 0),
                    'share_count': stats.get('share_count', 0),
                    'collect_count': stats.get('collect_count', 0),
                },
                'author': {
                    'nickname': author.get('nickname', ''),
                    'unique_id': author.get('unique_id', ''),
                    'uid': author.get('uid', ''),
                    'signature': author.get('signature', '')[:200],
                    'follower_count': author.get('follower_count', 0),
                }
            }
        except Exception as e:
            print(f"    API请求失败: {e}")
            return None

    def get_comments(self, video_id, max_comments=50):
        """通过API获取评论"""
        comments = []
        cursor = 0
        while len(comments) < max_comments:
            api_url = (
                f"https://www.douyin.com/aweme/v1/web/comment/list/"
                f"?aweme_id={video_id}&device_platform=webapp&aid=6383"
                f"&cursor={cursor}&count=20"
            )
            try:
                data = self.page.evaluate(f"""async () => {{
                    const res = await fetch('{api_url}', {{credentials: 'include'}});
                    return await res.json();
                }}""")
                if data.get('status_code') != 0:
                    break

                batch = data.get('comments', [])
                if not batch:
                    break

                for c in batch:
                    if len(comments) >= max_comments:
                        break
                    user = c.get('user', {})
                    comments.append({
                        'cid': c.get('cid'),
                        'text': c.get('text', ''),
                        'digg_count': c.get('digg_count', 0),
                        'reply_count': c.get('reply_comment_total', 0),
                        'create_time': c.get('create_time'),
                        'user': {
                            'nickname': user.get('nickname', ''),
                            'uid': user.get('uid', ''),
                        }
                    })

                cursor += len(batch)
                has_more = data.get('has_more', 0)

                if not has_more or cursor >= max_comments:
                    break

            except Exception as e:
                print(f"    评论API失败: {e}")
                break

        return comments

    def scrape(self, keyword, sort="time", max_videos=10, max_comments_per_video=50):
        """完整采集流程"""
        print(f"\n{'='*60}")
        print(f"抖音采集: {keyword}")
        print(f"排序: {sort}, 最多视频: {max_videos}, 每个视频最多评论: {max_comments_per_video}")
        print(f"{'='*60}")

        self.ensure_login()
        video_ids = self.search_videos(keyword, sort=sort, max_results=max_videos)

        results = []
        for i, vid in enumerate(video_ids):
            print(f"\n--- [{i+1}/{len(video_ids)}] 视频 {vid} ---")

            # 获取详情
            detail = self.get_video_detail(vid)
            if detail:
                print(f"  描述: {detail['description'][:80]}...")
                print(f"  点赞: {detail['stats']['digg_count']}, 评论: {detail['stats']['comment_count']}")
                print(f"  作者: {detail['author']['nickname']} (粉丝: {detail['author']['follower_count']})")

                # 获取评论(仅前几条高赞)
                comments = self.get_comments(vid, max_comments=max_comments_per_video)
                detail['comments'] = comments
                print(f"  评论: {len(comments)} 条")

                results.append(detail)
            else:
                print(f"  ❌ 获取失败")
            time.sleep(1)

        # 保存结果
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        output_file = os.path.join(OUTPUT_DIR, f"{keyword}_{timestamp}.json")
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)

        print(f"\n✓ 采集完成! {len(results)} 条视频, 保存到: {output_file}")
        return results

def main():
    keyword = sys.argv[1] if len(sys.argv) > 1 else "辞职做自媒体"
    sort = sys.argv[2] if len(sys.argv) > 2 else "time"
    max_videos = int(sys.argv[3]) if len(sys.argv) > 3 else 10

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA,
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox",
                  "--window-position=100,100"],
            viewport={"width": 1600, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        scraper = DouyinScraper(page, context)
        scraper.scrape(keyword, sort=sort, max_videos=max_videos, max_comments_per_video=30)

        print("\n浏览器保持10秒后关闭...")
        time.sleep(10)
        context.close()

if __name__ == "__main__":
    main()
