const { SESv2Client, SendEmailCommand } = require("@aws-sdk/client-sesv2");

const ses = new SESv2Client({
  endpoint: "http://floci:4566",
  region: "us-east-1",
  credentials: { accessKeyId: "test", secretAccessKey: "test" },
  maxAttempts: 1,
});

exports.handler = async ({ Records }) => {
  const messageIds = [];
  for (const record of Records) {
    const { runId } = JSON.parse(record.body);
    const { MessageId } = await ses.send(
      new SendEmailCommand({
        FromEmailAddress: process.env.FLOCI_SMOKE_SENDER,
        Destination: { ToAddresses: ["recipient@example.test"] },
        Content: {
          Simple: {
            Subject: { Data: `Gootip Floci smoke ${runId}` },
            Body: { Text: { Data: `Synthetic message for ${runId}` } },
          },
        },
      }),
    );
    messageIds.push(MessageId);
  }
  return { messageIds };
};
