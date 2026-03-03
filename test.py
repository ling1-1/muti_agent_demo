from openai import OpenAI

client = OpenAI(
  base_url="https://integrate.api.nvidia.com/v1",
  api_key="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"
)

completion = client.chat.completions.create(
  model="moonshotai/kimi-k2-5",
  messages=[
    {"role":"user","content":"你好"}
  ]
)

print(completion.choices[0].message)
