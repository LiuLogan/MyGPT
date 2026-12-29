# Codex Relay

本机 Windows 用户的单浏览器远程工作入口。绑定者可以通过 Codex 读写文件、执行命令，不要分享配对链接。仅供个人使用。不会自动开启公网访问。

## 安装与迁移

1. 复制或克隆整个仓库到本机固定目录。Windows 11 上安装 Python 3.12+（含 pythonw）、Node 22+、npm，以及支持 app-server、WebSocket capability-token 认证的 Codex CLI。推荐 npm install -g @openai/codex。先在目标用户下完成 codex login，打开一次本地工作对话。客户端和 CLI 的账号应一致。仅安装 ChatGPT 桌面应用不够。
2. 启动 Clash Verge 并自行配置线路和系统代理。默认查找 Program Files 下的 Clash Verge，其他版本在 config.local.json 覆盖 clash。脚本不改订阅、代理端口或系统代理模式。
3. 准备 WSL2 Ubuntu，启用 systemd，安装 python3-venv、iproute2 和 Tailscale。使用已有发行版时请先确认没有其他项目占用 /opt/codex-relay、用户 codexrelay 或 19466 端口。目标发行版内运行 sudo systemctl enable --now tailscaled 和 sudo tailscale up 完成设备登录。可使用独立 Ubuntu，发行版名称用 wsl -l -v 查询。
4. 复制 config.json 为 config.local.json 覆盖本机差异，例如 {"distro":"Ubuntu","clash":"D:\\Apps\\Clash Verge\\clash-verge.exe"}。codex 可指定原生 codex.exe 的绝对路径。catalog.json 是允许选择的模型和档位，按目标账号调整。只复制仓库不会迁移聊天记录、登录态、Clash 订阅和设备身份。
5. 在项目目录用 PowerShell 运行 ./Install.ps1 或双击 Install.cmd。安装依赖、部署 Linux 侧文件并创建当前用户启动快捷方式。仅在新机器需要对公网提供服务且已授权 Funnel 时，执行 python launch.py publish。该命令配置 /codex-lab/ 到 WSL 回环端口，先检查 tailscale funnel status 确认路径无冲突。已有映射不用重新发布。仅此路径用于常驻版，旧版 live 不在自启范围。
6. 常驻版运行后双击 Pair.cmd，复制完整网址到自己的浏览器，点绑定。网址使用目标 Tailscale 节点的 DNS 名称。一次性链接 15 分钟失效，领取后替换旧会话。浏览器授权 12 小时，退出或 python launch.py revoke 可撤销。授权只存摘要于 /var/lib/codex-relay，不延长已过期授权。不要在公共或不受信的终端绑定。旧实验版凭据不能迁移。

## 启动与排查

- 登录 Windows 后启动 pythonw 守护进程，检查 Clash 进程，拉起 WSL、Codex App Server 和网页。无需打开 Codex 图形客户端。等待网络就绪时会重试。端口在用时每分钟检查，不中断其他服务。旧实验版的进程仍在时应等电脑重启再配对。
- 手动启动用 python launch.py start。重复启动同一目录只保留一份。日志在 .local/startup.log 和 .local/host.log。主服务退出约 12 秒重试，任务不会自动重发。操作系统休眠、用户注销、守护进程被终止、网络中断时不保证可用。
- 移动目录或更新后重新运行安装脚本并重新登录 Windows。禁用自启可在 shell:startup 删除 Codex Relay.lnk 后注销。解绑先执行 python launch.py revoke。关闭公网路径需在对应 WSL 发行版单独取消该路径，避免清空其他服务。
- Windows 执行 python -m compileall -q -x node_modules . 和 node --check client.cjs。安装后在项目根目录执行 wsl -d OwuMobile -u codexrelay -e /opt/codex-relay/env/bin/python -B test_binding.py（替换发行版名）。此测试只使用临时授权目录。
- 实现依赖 Codex App Server 协议和当前用户 .codex/thread_history_1.sqlite 结构。跨版本迁移后检查历史、模型和新消息。公网转发依赖 Tailscale 的 DNS 和 Funnel 权限。

## 现有机主浏览器迁移

本机常驻版使用 config.local.json 中的 19468 端口。仅当本机预置 legacy 标记且旧服务实例和原浏览器授权均验证通过时，访问 Lab 首页才会一次性换发长期绑定，并清除旧试用 Cookie。长期绑定无服务端时限，浏览器 Cookie 每次访问首页续期 365 天。退出、撤销或重新配对会使它失效。新设备默认仍为 12 小时。上线用户管理时须撤销迁移授权。
## 实验分支使用说明

分支 research/r1-r3 尚未替换正式入口。不要将实验实例指向当前正式授权目录。默认配置不含第二台电脑，也不包含个人凭据。

- 每台电脑使用独立域名，绑定在各自域名下有效。将下列 nodes 字段加入各自的 config.local.json，保留已有端口和发行版。节点不传递凭据，点击后在新标签页打开目标工作区，原任务继续运行。未配置时不显示选择器。此版不推测远端在线状态。
- 运行 python launch.py trusted 创建 15 分钟一次性链接，领取后长期有效。普通 pair 仍为 12 小时。不要将链接发送给他人，持有者获得完整工作权限。使用 python launch.py devices 查看设备编号，python launch.py remove device-编号 单独撤销，python launch.py revoke 全部撤销。旧版 session 代表原有浏览器。退出仅清除当前设备。
- 另一设备上打开侧栏，点击“接续正在运行的任务”。只接入当前节点 Relay 正在管理的单一任务。不能接管操作系统重启前已终止的进程，也不控制独立图形客户端的任务。
- 本节覆盖上文单设备说明。长效绑定每次打开首页刷新浏览器有效期，清除站点数据后需要重新配对。

示例配置片段

    {"nodes":[{"name":"家里","host":"home.example.ts.net"},{"name":"工作","host":"work.example.ts.net"}]}

## 隔离复测

从仓库根目录执行 npm ci。测试需要本机 Chrome。以下命令不向真实模型提交问题。

    node research/shared.mjs "桌面端附带的 codex.exe 绝对路径"
    node research/relay-ui.mjs
    node research/render.mjs
    wsl -d OwuMobile -u codexrelay -e /opt/codex-relay/env/bin/python -B -m unittest test_binding test_handoff

前者创建临时 CODEX_HOME 和本地模拟服务。网页测试使用拦截的响应、离线内容和临时授权目录。不要将实际聊天数据作为测试夹具提交。
