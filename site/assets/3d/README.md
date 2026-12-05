# 3D（three.js）

- three.js 0.187.0（npm の three@0.187.0。MIT ライセンス、LICENSE-three.txt）
- three.module.min.js：build/three.module.js を esbuild でひとつにまとめて縮めたもの
  （`esbuild package/build/three.module.js --bundle --minify --format=esm --legal-comments=inline`）
- addons/：examples/jsm から、使うものだけ（GLTFLoader と、それが読む BufferGeometryUtils・SkeletonUtils、OrbitControls）
- player.glb：試合シミュレーションの3D表示の選手（Codex で作成）

サイトでは /3d/ に写す（site/build.py の copy_assets。この README は写さない）。
