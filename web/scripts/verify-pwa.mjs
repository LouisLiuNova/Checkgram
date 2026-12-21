import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const publicDir = resolve(process.cwd(), '.output/public')
const requiredFiles = ['index.html', 'manifest.webmanifest', 'sw.js']

for (const file of requiredFiles) {
  const fullPath = resolve(publicDir, file)
  if (!existsSync(fullPath)) {
    console.error(`[verify-pwa] 缺少必要产物: ${fullPath}`)
    process.exit(1)
  }
}

const swContent = readFileSync(resolve(publicDir, 'sw.js'), 'utf8')

// 1. 检查预缓存条目中是否存在重复 URL（Workbox 会在注册阶段直接抛错）
const urlMatches = [...swContent.matchAll(/\{url:\s*(['"`])([^'"`]+)\1\s*,/g)]
if (urlMatches.length === 0) {
  console.error('[verify-pwa] 未能在 sw.js 中解析到预缓存条目')
  process.exit(1)
}

const seenUrls = new Set()
const duplicates = new Set()
for (const match of urlMatches) {
  const url = match[2]
  if (seenUrls.has(url)) {
    duplicates.add(url)
  }
  seenUrls.add(url)
}

if (duplicates.size > 0) {
  console.error(`[verify-pwa] sw.js 存在重复预缓存 URL: ${[...duplicates].join(', ')}`)
  process.exit(1)
}

// 2. 检查 navigateFallback 目标是否命中预缓存列表（兼容不同压缩引号风格）
const fallbackMatch = swContent.match(/\(\s*(['"`])([^'"`]+)\1\s*\)\s*,\s*\{\s*denylist\s*:/)
if (!fallbackMatch) {
  console.error('[verify-pwa] 未能在 sw.js 中找到 navigateFallback 回退配置')
  process.exit(1)
}

const fallbackUrl = fallbackMatch[2]
if (!seenUrls.has(fallbackUrl)) {
  console.error(
    `[verify-pwa] navigateFallback 目标 "${fallbackUrl}" 不在预缓存列表中（共 ${seenUrls.size} 项）`,
  )
  process.exit(1)
}

// 3. 检查 /api/* 已从导航回退排除且配置为 NetworkOnly
if (!swContent.includes('/^\\/api\\//')) {
  console.error('[verify-pwa] sw.js 缺少 /api/ 导航回退 denylist 规则')
  process.exit(1)
}

if (!swContent.includes('/^\\/api\\/.*/i')) {
  console.error('[verify-pwa] sw.js 缺少 /api/* NetworkOnly 运行时路由规则')
  process.exit(1)
}

console.log(
  `[verify-pwa] 校验通过: ${seenUrls.size} 个唯一预缓存条目, navigateFallback="${fallbackUrl}", API 路由已排除缓存`,
)
