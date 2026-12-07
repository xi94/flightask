resource "aws_instance" "flightask" {
  ami                  = local.ami_id
  instance_type        = var.ec2_type
  subnet_id            = local.subnet_id
  key_name             = local.keypair
  iam_instance_profile = aws_iam_instance_profile.flightask.name

  vpc_security_group_ids = [aws_security_group.flightask.id]

  user_data = templatefile("${path.module}/user-data.sh.tpl", {
    repo_url         = var.repo_url
    region           = var.region
    ai_provider      = var.ai_provider
    gemini_model     = var.gemini_model
    bedrock_model_id = var.bedrock_model_id
    param_prefix     = var.param_prefix
  })
  user_data_replace_on_change = true

  tags = {
    Name = local.name
  }
}
