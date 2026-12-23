# tailor-image

Just a quick script to generate a docker image for package test pipines to use.

Long term all sorts of images...

- Docker
- LXD
- Bare metal

 ...should be generated here using something like Packer, for purposes of:

 - machine installation
 - developer use
 - automated test environments

Published `dev` builds use a temporary Buildx `docker-container` builder and
import/export an ECR cache at `<image-tag>-cache`. The runtime image is loaded
locally for Ansible provisioning before the final image is pushed. Jenkins
`invalidate_cache` skips importing the cache and rebuilds it. Unpublished
builds and other images do not read or write the registry cache.
