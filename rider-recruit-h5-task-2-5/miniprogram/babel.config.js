// babel-preset-taro 必须显式挂上，否则 .tsx 里的类型标注不会被剥离
// （报 "Unexpected token, expected ','"）。
module.exports = {
  presets: [
    [
      'taro',
      {
        framework: 'react',
        ts: true,
      },
    ],
  ],
}
