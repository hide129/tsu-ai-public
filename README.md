# Tsu Boat Race Data Pipeline

津競艇のレース結果、出走表、直前情報、オッズHTMLを収集し、
分析用CSVへ変換するPythonデータパイプラインです。

## Features

- SeleniumによるHTML収集
- BeautifulSoupによるHTMLパース
- 日別CSVの生成
- master CSVへの統合
- 直前情報・出走表・オッズ情報の結合
- 展示タイム、展示ST、モーター成績などの特徴量生成

## Tech Stack

- Python
- Selenium
- BeautifulSoup4
- pandas
- NumPy

## Project Structure

```text
tsu-ai-public/
├─ src/
│  ├─ collect/
│  ├─ parse/
│  ├─ merge/
│  └─ feature/
├─ sample_data/
├─ docs/
├─ requirements.txt
└─ README.md

このリポジトリはポートフォリオ用に一部処理を簡略化しています。
実データおよび検証用ロジックの一部は含めていません。