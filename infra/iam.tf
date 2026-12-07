# The server gets its AWS permissions from an IAM role (instance profile),
# so no AWS keys are ever stored on the server or in Git.

resource "aws_iam_role" "flightask" {
  name = local.name
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Least privilege: read only this app's secrets, and call Bedrock only when Bedrock is used.
resource "aws_iam_role_policy" "flightask" {
  name = local.name
  role = aws_iam_role.flightask.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [{
        Sid      = "ReadAppSecrets"
        Effect   = "Allow"
        Action   = "ssm:GetParameter"
        Resource = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter${var.param_prefix}/*"
      }],
      var.ai_provider == "bedrock" ? [{
        Sid    = "InvokeBedrock"
        Effect = "Allow"
        Action = "bedrock:InvokeModel" # also covers the Converse API
        Resource = [
          "arn:aws:bedrock:*::foundation-model/*",
          "arn:aws:bedrock:*:${data.aws_caller_identity.current.account_id}:inference-profile/*",
        ]
      }] : []
    )
  })
}

resource "aws_iam_instance_profile" "flightask" {
  name = local.name
  role = aws_iam_role.flightask.name
}
