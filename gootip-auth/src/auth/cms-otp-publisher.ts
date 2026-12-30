import { SendMessageCommand, SQSClient } from '@aws-sdk/client-sqs';

import type { AppEnv } from '../config/env.js';

export interface CmsOtpEmailRequestedV1 {
  version: 1;
  type: 'cms-otp-email-requested';
  jobId: string;
}

export type CmsOtpPublisher = (job: CmsOtpEmailRequestedV1) => Promise<void>;

export const createCmsOtpSqsPublisher = (
  queueUrl: string,
  endpoint: AppEnv['AUTH_CMS_OTP_SQS_ENDPOINT'],
): CmsOtpPublisher => {
  const client = new SQSClient(
    endpoint
      ? {
          endpoint,
          region: 'us-east-2',
          credentials: { accessKeyId: 'test', secretAccessKey: 'test' },
          useQueueUrlAsEndpoint: false,
        }
      : {},
  );

  return async ({ version, type, jobId }) => {
    await client.send(
      new SendMessageCommand({
        QueueUrl: queueUrl,
        MessageBody: JSON.stringify({ version, type, jobId }),
      }),
      { abortSignal: AbortSignal.timeout(5_000) },
    );
  };
};
