# MyGPT 提交署名

每次提交按实际贡献署名。共享工作目录里使用单次提交身份，保留仓库所有者的 Git 默认身份。

- Codex 使用 git -c user.name=Codex -c user.email=codex@mygpt.invalid commit -m "[Codex] 简述变更"
- 豆包使用 git -c user.name=Doubao -c user.email=doubao@mygpt.invalid commit -m "[Doubao] 简述变更"
- 双方共同编写时，由主要作者提交，并在末尾空一行附上另一方的 Co-authored-by 署名。
- 豆包只参与验证时，提交正文使用 Tested-by: Doubao <doubao@mygpt.invalid>，写明已验证的范围。未经明确安排，豆包不提交、不推送。

历史说明：359a52c 和 c6154b4 由 Codex 提交，当时使用本机默认 Git 身份。保留原提交编号。
